import json
import re
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.routes.rag import RagFilters
from app.db.engine import get_db
from app.ingest import arxiv, semantic_scholar
from app.rag.pipeline import retrieve
from app.services.llm_client import LLMError, get_llm_client

router = APIRouter(prefix="/literature", tags=["literature"])

NO_SOURCES = "没有检索到相关文献。请切换/增加数据源（本地知识库或在线检索），或先在「知识库」入库相关论文后再试。"

_SYSTEM = (
    "你是时间序列预测领域的学术写作助手。严格要求："
    "1) 只能依据【给定文献片段】撰写，不得编造文献、作者、结论或数据；"
    "2) 引用来源用 [n] 标注，n 对应片段编号；"
    "3) 采用批判性综合（比较、归纳、指出矛盾与局限），不要逐篇罗列；"
    "4) 明确识别研究空白与未来方向；"
    "5) 使用规范的 Markdown；必要的公式用 $...$；"
    "6) 直接输出正文，不要复述任务，不要中途停止；"
    "7) 不要输出你的推理/思考过程，只输出最终成文的正文。"
)

# Split writing into a few chunks so the model actually finishes (its "thinking"
# budget otherwise truncates a single long completion mid-sentence).
_SECTIONS: dict[str, list[str]] = {
    "review": [
        "撰写综述的标题（# 一级标题）、摘要（150-250 字）、关键词；接着写「1 引言」（研究背景与意义、研究问题、综述范围与结构）。使用 Markdown 标题。",
        "撰写「2 研究方法」（检索策略、筛选标准、分析框架）与「3 主题综述」（按 2-4 个主题或技术路线批判性综合文献、比较方法与结果，引用 [n]）。",
        "撰写「4 讨论与研究空白」（主要发现、争议与矛盾、方法局限；明确列出 2-4 个研究空白）与「5 结论与未来方向」。",
        "撰写「参考文献」：按 [n] 列出所用片段的标题、期刊/会议、年份。",
    ],
    "proposal": [
        "撰写开题报告题目（# 一级标题）、「1 研究背景与意义」、「2 国内外研究现状」（按技术路线/主题归纳，引用 [n]）。",
        "撰写「3 存在的问题与研究空白」（2-4 点）、「4 研究目标与研究内容」、「5 关键科学问题」。",
        "撰写「6 技术路线」（可与文献方法对比，必要时用公式）、「7 创新点」、「8 实验计划与进度」（数据集/基线/指标 MAE、RMSE、MAPE）、「9 预期成果」。",
        "撰写「参考文献」：按 [n] 列出所用片段的标题、期刊/会议、年份。",
    ],
}


class LiteratureRequest(BaseModel):
    topic: str = Field(min_length=1)
    kind: str = "review"  # review | proposal
    source: str = "both"  # local | online | both
    top_k: int = 8
    filters: RagFilters | None = None
    stream: bool = True


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _context(sources: list[dict]) -> str:
    blocks = []
    for i, s in enumerate(sources, 1):
        title = s.get("title") or "（无标题）"
        meta = " · ".join(str(x) for x in [s.get("venue"), s.get("year")] if x)
        section = s.get("section") or ""
        page = s.get("page")
        head = f"[{i}] {title}" + (f" · {meta}" if meta else "") + (f" · {section}" if section else "")
        if page:
            head += f" (p.{page})"
        text = (s.get("text") or "").strip()
        if len(text) > 1000:
            text = text[:1000] + "…"
        blocks.append(f"{head}\n{text}")
    return "\n\n".join(blocks)


def _section_prompt(topic: str, kind: str, context: str, instruction: str) -> str:
    label = "开题报告" if kind == "proposal" else "文献综述"
    return (
        f"{_SYSTEM}\n\n"
        f"【研究主题 / 研究问题】\n{topic}\n\n"
        f"【给定文献片段】\n{context if context else '（无）'}\n\n"
        f"【本次写作任务】\n{instruction}\n\n"
        f"这是《{label}》的一部分。只写这一部分，输出正文与必要的 Markdown 标题；"
        "片段不足以支撑的论点请明确说明“现有文献未覆盖”，不要编造。力求完整，不要中途停止。"
    )


def _norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def _merge_sources(local: list[dict], online: list[dict], cap: int) -> list[dict]:
    seen: set[str] = set()
    merged: list[dict] = []
    for src in list(local) + list(online):
        key = _norm_title(src.get("title"))
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        merged.append(src)
    return merged[:cap]


async def _online_sources(topic: str, limit: int) -> list[dict]:
    results: list[dict] = []
    try:
        entries = await arxiv.search(query=topic, max_results=limit)
    except Exception:
        entries = []
    for e in entries:
        results.append(
            {
                "id": f"arxiv:{e.get('arxiv_id')}",
                "title": e.get("title") or "",
                "authors": ", ".join(e.get("authors") or []),
                "year": e.get("year"),
                "venue": "arXiv",
                "section": "abstract",
                "page": 1,
                "text": e.get("summary") or e.get("title") or "",
                "score": 0.0,
                "origin": "online",
                "url": e.get("pdf_url") or "",
                "citations": None,
            }
        )
    try:
        papers = await semantic_scholar.search(topic, max_results=limit)
    except Exception:
        papers = []
    for p in papers:
        results.append(
            {
                "id": f"s2:{_norm_title(p.get('title'))[:32]}",
                "title": p.get("title") or "",
                "authors": ", ".join(p.get("authors") or []),
                "year": p.get("year"),
                "venue": p.get("venue") or "Semantic Scholar",
                "section": "abstract",
                "page": 1,
                "text": p.get("abstract") or p.get("title") or "",
                "score": 0.0,
                "origin": "online",
                "url": p.get("url") or "",
                "citations": p.get("citations"),
            }
        )
    return results


async def _gather_sources(req: LiteratureRequest, db: Session) -> list[dict]:
    filters = req.filters.model_dump() if req.filters else None
    top_k = max(1, min(req.top_k, 15))
    mode = req.source if req.source in ("local", "online", "both") else "both"

    local: list[dict] = []
    if mode in ("local", "both"):
        local = await retrieve(db, req.topic, top_k, filters)
        for src in local:
            src["origin"] = "local"
    online: list[dict] = []
    if mode in ("online", "both"):
        online = await _online_sources(req.topic, min(top_k, 6))
    return _merge_sources(local, online, cap=max(6, min(15, top_k * 2)))


@router.post("/generate")
async def generate(req: LiteratureRequest, db: Session = Depends(get_db)):
    kind = "proposal" if req.kind == "proposal" else "review"
    sources = await _gather_sources(req, db)
    llm = get_llm_client()
    sections = _SECTIONS[kind]

    if not sources:
        if req.stream:
            async def empty_stream():
                yield _sse({"delta": NO_SOURCES})
                yield _sse({"done": True})

            return StreamingResponse(empty_stream(), media_type="text/event-stream")
        return {"code": 0, "message": "ok", "data": {"answer": NO_SOURCES, "sources": []}}

    if not llm.configured:
        msg = "LLM 未配置，无法生成。"
        if req.stream:
            async def err_stream():
                yield _sse({"sources": sources})
                yield _sse({"error": msg})

            return StreamingResponse(err_stream(), media_type="text/event-stream")
        return {"code": 0, "message": "ok", "data": {"answer": msg, "sources": sources}}

    context = _context(sources)
    session = str(uuid.uuid4())

    if not req.stream:
        parts = []
        for instruction in sections:
            prompt = _section_prompt(req.topic, kind, context, instruction)
            text = ""
            for attempt in range(2):
                try:
                    text = await llm.complete_answer(
                        [{"role": "user", "content": prompt}],
                        session,
                        max_tokens=4096 if attempt == 0 else 6000,
                    )
                    break
                except LLMError:
                    text = ""
            parts.append(text.strip() if text else "_（本节内容生成失败，已跳过）_")
        answer = "\n\n".join(parts)
        return {"code": 0, "message": "ok", "data": {"answer": answer, "sources": sources}}

    async def stream():
        yield _sse({"sources": sources})
        failed = 0
        for idx, instruction in enumerate(sections):
            yield _sse({"stage": idx + 1, "total": len(sections)})
            prompt = _section_prompt(req.topic, kind, context, instruction)
            text = ""
            for attempt in range(2):
                try:
                    text = await llm.complete_answer(
                        [{"role": "user", "content": prompt}],
                        session,
                        max_tokens=4096 if attempt == 0 else 6000,
                    )
                    break
                except LLMError:
                    text = ""
            if not text:
                failed += 1
                yield _sse({"delta": "\n\n_（本节内容生成失败，已跳过）_\n"})
                continue
            if idx > 0:
                text = "\n\n" + text.strip()
            for i in range(0, len(text), 220):
                yield _sse({"delta": text[i : i + 220]})
        if failed:
            yield _sse({"warning": f"有 {failed} 个章节未能生成正文，已跳过；可稍后重试补齐。"})
        yield _sse({"done": True})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
