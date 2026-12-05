import html
import json
import os
import re
import uuid

import fitz  # PyMuPDF
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.db.engine import get_db
from app.db.models import Paper, PaperChunk, PaperInsights
from app.services.llm_client import LLMError, get_llm_client

router = APIRouter(prefix="/ppt", tags=["ppt"])

TEAL = RGBColor(0x0F, 0x76, 0x6E)
INK = RGBColor(0x1F, 0x23, 0x29)
MUTED = RGBColor(0x6A, 0x6F, 0x78)
FONT = "Microsoft YaHei"

_CAPTION_RE = re.compile(r"^(figure|fig\.?|table|图|表)\s*\d", re.I)


def _clean(text: str | None) -> str:
    return html.unescape(text or "").strip()


class PptRequest(BaseModel):
    paper_id: str | None = None
    paper_ids: list[str] = []
    slides: int = 12


def _source_text(paper: Paper, insights: PaperInsights | None, chunks: list[PaperChunk]) -> str:
    lines = [f"标题: {_clean(paper.title)}"]
    if paper.authors:
        lines.append(f"作者: {_clean(paper.authors)}")
    meta = " · ".join(_clean(str(x)) for x in [paper.venue, paper.year] if x)
    if meta:
        lines.append(f"来源: {meta}")
    if insights:
        for label, val in [
            ("模型", insights.model_name),
            ("研究问题", insights.research_problem),
            ("核心方法", insights.core_method),
            ("模型架构", insights.model_architecture),
            ("实验设置", insights.experimental_setup),
        ]:
            if val:
                lines.append(f"{label}: {_clean(val)}")
        if insights.innovations:
            lines.append("创新点: " + "；".join(_clean(x) for x in insights.innovations))
        if insights.datasets:
            lines.append("数据集: " + "、".join(_clean(x) for x in insights.datasets))
        if insights.metrics:
            lines.append("指标: " + "、".join(_clean(x) for x in insights.metrics))
    for ch in chunks:
        text = _clean(ch.text)
        if text:
            lines.append(text[:700])
    return "\n".join(lines)


def _fallback_slides(papers: list[Paper], insights_list: list[PaperInsights | None]) -> list[dict]:
    if len(papers) == 1:
        paper, insights = papers[0], insights_list[0]
        subtitle = " · ".join(_clean(str(x)) for x in [paper.authors, paper.venue, paper.year] if x)
        slides = [
            {"title": _clean(paper.title) or "论文汇报", "bullets": [subtitle] if subtitle else [], "notes": "标题页。"}
        ]
        if insights:
            def add(label, text):
                if text and str(text).strip():
                    parts = [
                        p.strip()
                        for p in re.split(r"[。；;!?！？\n]", _clean(str(text)))
                        if p.strip()
                    ]
                    bullets = [p[:46] for p in parts][:6] or [_clean(str(text))[:60]]
                    slides.append({"title": label, "bullets": bullets, "notes": ""})

            add("研究问题", insights.research_problem)
            add("核心方法", insights.core_method)
            add("模型架构", insights.model_architecture)
            if insights.innovations:
                slides.append(
                    {"title": "主要创新点", "bullets": [_clean(x) for x in insights.innovations[:4]], "notes": ""}
                )
            combo = []
            if insights.datasets:
                combo.append("数据集：" + "、".join(_clean(x) for x in insights.datasets))
            if insights.metrics:
                combo.append("评价指标：" + "、".join(_clean(x) for x in insights.metrics))
            if combo:
                slides.append({"title": "实验数据与指标", "bullets": combo, "notes": ""})
        return slides

    slides = [{"title": "论文对比汇报", "bullets": [f"共 {len(papers)} 篇相关论文"], "notes": "总览。"}]
    for paper, insights in zip(papers, insights_list):
        bullets = []
        if insights:
            if insights.research_problem:
                bullets.append("问题：" + _clean(insights.research_problem)[:40])
            if insights.core_method:
                bullets.append("方法：" + _clean(insights.core_method)[:40])
            if insights.datasets:
                bullets.append("数据：" + "、".join(_clean(x) for x in insights.datasets[:3]))
        if not bullets:
            bullets = [_clean(paper.title)]
        title = _clean(insights.model_name) if insights and insights.model_name else _clean(paper.title)
        slides.append({"title": title[:40], "bullets": bullets[:4], "notes": ""})
    slides.append(
        {
            "title": "对比与结论",
            "bullets": ["比较各篇的问题、方法与实验设置", "可进一步统一数据集与指标进行复现"],
            "notes": "对比小结。",
        }
    )
    return slides


def _parse_slides(text: str) -> list[dict]:
    text = text.strip()
    text = re.sub(r"```(?:json)?", "", text).replace("```", "").strip()
    match = re.search(r"\[[\s\S]*\]", text)
    candidate = match.group(0) if match else text
    candidate = re.sub(r",(\s*[\]}])", r"\1", candidate)  # drop trailing commas
    arr = []
    try:
        arr = json.loads(candidate)
    except ValueError:
        for block in re.finditer(r"\{[^{}]*\}", candidate):
            try:
                arr.append(json.loads(re.sub(r",(\s*[\]}])", r"\1", block.group(0))))
            except ValueError:
                continue
    if not isinstance(arr, list):
        return []
    slides = []
    for item in arr:
        if not isinstance(item, dict):
            continue
        title = _clean(str(item.get("title") or ""))
        bullets = item.get("bullets") or []
        if not isinstance(bullets, list):
            bullets = [str(bullets)]
        bullets = [_clean(str(b)) for b in bullets if str(b).strip()][:5]
        notes = _clean(str(item.get("notes") or ""))
        if title:
            slides.append({"title": title, "bullets": bullets, "notes": notes})
    return slides


def _save_pix(pix: "fitz.Pixmap", path: str) -> None:
    pix.save(path)
    try:
        im = Image.open(path)
        if im.width > 1700:
            im = im.resize((1700, int(im.height * 1700 / im.width)))
            im.save(path)
    except Exception:
        pass


def _caption_blocks(page) -> list[tuple[str, tuple]]:
    items: list[tuple[str, tuple]] = []
    try:
        data = page.get_text("dict")
    except Exception:
        return items
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        parts = []
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                parts.append(span.get("text", ""))
        text = _clean(" ".join(parts))
        if 6 < len(text) < 300 and _CAPTION_RE.match(text):
            items.append((text, tuple(block.get("bbox") or (0, 0, 0, 0))))
    return items


def _table_text(paper: Paper, max_tables: int = 3, max_rows: int = 8) -> str:
    if not paper.file_path or not os.path.exists(paper.file_path):
        return ""
    try:
        doc = fitz.open(paper.file_path)
    except Exception:
        return ""
    out: list[str] = []
    try:
        for pno in range(len(doc)):
            if len(out) >= max_tables:
                break
            try:
                tables = doc[pno].find_tables()
            except Exception:
                continue
            for tab in getattr(tables, "tables", [])[:1]:
                try:
                    rows = tab.extract()
                except Exception:
                    continue
                lines = []
                for row in rows[:max_rows]:
                    cells = [_clean("" if c is None else str(c)) for c in row]
                    if any(cells):
                        lines.append(" | ".join(cells))
                if lines:
                    out.append(f"[第 {pno + 1} 页表格]\n" + "\n".join(lines))
    finally:
        doc.close()
    return "\n\n".join(out)


def _extract_assets(papers: list[Paper], out_dir: str, max_total: int = 6) -> list[dict]:
    os.makedirs(out_dir, exist_ok=True)
    assets: list[dict] = []
    for pi, paper in enumerate(papers):
        if len(assets) >= max_total:
            break
        if not paper.file_path or not os.path.exists(paper.file_path):
            continue
        try:
            doc = fitz.open(paper.file_path)
        except Exception:
            continue
        paper_title = _clean(paper.title)
        per_paper = 0
        used_pages: set[int] = set()

        # 1) crop the figure/table region on pages that carry a caption
        for pno in range(len(doc)):
            if len(assets) >= max_total or per_paper >= 3:
                break
            page = doc[pno]
            pw, ph = page.rect.width, page.rect.height
            for caption, bbox in _caption_blocks(page):
                if len(assets) >= max_total or per_paper >= 3:
                    break
                if pno in used_pages:
                    continue
                x0, y0, x1, y1 = bbox
                rect = None
                if re.match(r"^(table|表)", caption, re.I):
                    try:
                        tables = page.find_tables()
                        best = None
                        best_dist = 1e9
                        for tab in getattr(tables, "tables", []):
                            bx0, by0, bx1, by1 = tab.bbox
                            dist = abs(by0 - y1)
                            if by0 >= y1 - 12 and dist < best_dist:
                                best, best_dist = tab, dist
                        if best is None:
                            for tab in getattr(tables, "tables", []):
                                bx0, by0, bx1, by1 = tab.bbox
                                dist = abs((by0 + by1) / 2 - (y0 + y1) / 2)
                                if dist < best_dist:
                                    best, best_dist = tab, dist
                        if best is not None:
                            bx0, by0, bx1, by1 = best.bbox
                            pad = 6
                            rect = fitz.Rect(
                                max(8, bx0 - pad),
                                max(8, by0 - pad),
                                min(pw - 8, bx1 + pad),
                                min(ph - 8, by1 + pad),
                            )
                    except Exception:
                        rect = None
                if rect is None:
                    # two-column aware: crop only within the caption's column
                    right = x0 > pw * 0.5
                    cx0 = pw * 0.5 + 6 if right else 14
                    cx1 = pw - 14 if right else pw * 0.5 - 6
                    if y0 > ph * 0.45:
                        top = max(14, y0 - ph * 0.5)
                        rect = fitz.Rect(cx0, top, cx1, max(top + 40, y0 - 4))
                    else:
                        factor = 0.34 if re.match(r"^(table|表)", caption, re.I) else 0.5
                        bottom = min(ph - 14, y1 + ph * factor)
                        rect = fitz.Rect(cx0, min(y1 + 4, ph - 30), cx1, max(bottom, y1 + 40))
                if rect.height < ph * 0.10 or rect.width < pw * 0.18:
                    rect = page.rect
                try:
                    pix = page.get_pixmap(dpi=200, clip=rect)
                    filename = f"cap{pi}_{pno + 1}_{per_paper}.png"
                    path = os.path.join(out_dir, filename)
                    _save_pix(pix, path)
                    kind = "table" if re.match(r"^(table|表)", caption, re.I) else "figure"
                    assets.append(
                        {"path": path, "caption": caption, "page": pno + 1, "paper": paper_title, "kind": kind}
                    )
                    per_paper += 1
                    used_pages.add(pno)
                except Exception:
                    pass

        # 2) fallback: large embedded images if no caption pages produced assets
        if per_paper == 0:
            for pno in range(len(doc)):
                if len(assets) >= max_total or per_paper >= 2:
                    break
                try:
                    page = doc[pno]
                    images = page.get_images(full=True)
                except Exception:
                    continue
                for image in images:
                    if len(assets) >= max_total or per_paper >= 2:
                        break
                    try:
                        pix = fitz.Pixmap(doc, image[0])
                        if pix.n - pix.alpha >= 4:
                            pix = fitz.Pixmap(fitz.csRGB, pix)
                        if pix.width < 360 or pix.height < 240:
                            continue
                        filename = f"img{pi}_{pno + 1}_{image[0]}.png"
                        path = os.path.join(out_dir, filename)
                        _save_pix(pix, path)
                        assets.append(
                            {
                                "path": path,
                                "caption": f"论文插图（第 {pno + 1} 页）",
                                "page": pno + 1,
                                "paper": paper_title,
                                "kind": "figure",
                            }
                        )
                        per_paper += 1
                    except Exception:
                        pass
        doc.close()
    return assets


def _set_run(run, size: int, color: RGBColor, bold: bool = False):
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.bold = bold
    run.font.name = FONT


def _add_asset_slide(prs, asset: dict) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    title = _clean(asset.get("caption"))[:48] or "论文图表"
    tb = slide.shapes.add_textbox(Inches(0.8), Inches(0.35), Inches(11.7), Inches(0.8))
    p = tb.text_frame.paragraphs[0]
    p.text = title
    _set_run(p.runs[0], 20, INK, bold=True)
    underline = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.85), Inches(1.12), Inches(1.4), Inches(0.05)
    )
    underline.fill.solid()
    underline.fill.fore_color.rgb = TEAL
    underline.line.fill.background()

    try:
        with Image.open(asset["path"]) as im:
            iw, ih = im.size
    except Exception:
        return
    box_w, box_h = 11.6, 4.6
    ratio = min(box_w / iw, box_h / ih)
    w_in, h_in = iw * ratio, ih * ratio
    left = Inches((13.333 - w_in) / 2)
    top = Inches(1.5 + (box_h - h_in) / 2)
    slide.shapes.add_picture(asset["path"], left, top, Inches(w_in), Inches(h_in))

    src = f"来源：{_clean(asset.get('paper'))} · 第 {asset.get('page')} 页"
    cb = slide.shapes.add_textbox(Inches(0.8), Inches(6.95), Inches(11.7), Inches(0.35))
    cp = cb.text_frame.paragraphs[0]
    cp.text = src
    _set_run(cp.runs[0], 11, MUTED)


def _build_pptx(papers: list[Paper], slides: list[dict], assets: list[dict], path: str) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]
    first = slides[0] if slides else {"title": _clean(papers[0].title), "bullets": []}
    paper = papers[0]

    slide = prs.slides.add_slide(blank)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.7), Inches(0.12), Inches(2.1))
    bar.fill.solid()
    bar.fill.fore_color.rgb = TEAL
    bar.line.fill.background()
    box = slide.shapes.add_textbox(Inches(1.15), Inches(1.4), Inches(11), Inches(2.4))
    box.text_frame.word_wrap = True
    p = box.text_frame.paragraphs[0]
    p.text = _clean(first.get("title")) or _clean(paper.title)
    _set_run(p.runs[0], 36, INK, bold=True)
    sub = slide.shapes.add_textbox(Inches(1.2), Inches(3.9), Inches(11), Inches(1.6))
    sub.text_frame.word_wrap = True
    lines = first.get("bullets") or []
    if not lines:
        meta = " · ".join(_clean(str(x)) for x in [paper.authors, paper.venue, paper.year] if x)
        lines = [meta] if meta else []
    for i, line in enumerate(lines[:3]):
        para = sub.text_frame.paragraphs[0] if i == 0 else sub.text_frame.add_paragraph()
        para.text = _clean(str(line))
        _set_run(para.runs[0], 18, MUTED)

    for item in slides[1:]:
        slide = prs.slides.add_slide(blank)
        tb = slide.shapes.add_textbox(Inches(0.8), Inches(0.45), Inches(11.7), Inches(0.9))
        tb.text_frame.word_wrap = True
        tp = tb.text_frame.paragraphs[0]
        tp.text = _clean(item.get("title"))
        _set_run(tp.runs[0], 26, INK, bold=True)
        underline = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0.85), Inches(1.32), Inches(1.6), Inches(0.055)
        )
        underline.fill.solid()
        underline.fill.fore_color.rgb = TEAL
        underline.line.fill.background()
        body = slide.shapes.add_textbox(Inches(0.95), Inches(1.75), Inches(11.4), Inches(4.9))
        body.text_frame.word_wrap = True
        for i, b in enumerate(item.get("bullets") or []):
            para = body.text_frame.paragraphs[0] if i == 0 else body.text_frame.add_paragraph()
            para.text = f"• {_clean(str(b))}"
            _set_run(para.runs[0], 18, INK)
            para.space_after = Pt(12)
        notes = item.get("notes")
        if notes:
            slide.notes_slide.notes_text_frame.text = _clean(notes)

    for asset in assets:
        _add_asset_slide(prs, asset)

    prs.save(path)


@router.post("/generate")
async def generate_ppt(req: PptRequest, db: Session = Depends(get_db)) -> dict:
    ids = req.paper_ids or ([req.paper_id] if req.paper_id else [])
    ids = [i for i in ids if i][:5]
    if not ids:
        raise HTTPException(status_code=400, detail="paper_id or paper_ids required")
    papers: list[Paper] = []
    for pid in ids:
        paper = db.get(Paper, pid)
        if paper is not None:
            papers.append(paper)
    if not papers:
        raise HTTPException(status_code=404, detail="paper not found")

    insights_list = [db.get(PaperInsights, p.id) for p in papers]
    source_parts = []
    for idx, (paper, insights) in enumerate(zip(papers, insights_list), 1):
        chunks = (
            db.query(PaperChunk)
            .filter(PaperChunk.paper_id == paper.id)
            .order_by(PaperChunk.chunk_index)
            .limit(6)
            .all()
        )
        part = f"=== 论文 {idx} ===\n" + _source_text(paper, insights, chunks)
        table_text = _table_text(paper)
        if table_text:
            part += "\n\n【原文表格数据】\n" + table_text
        source_parts.append(part)
    source = "\n\n".join(source_parts)

    n = max(6, min(req.slides, 18))
    slides: list[dict] = []
    llm = get_llm_client()
    if llm.configured:
        scope = (
            f"这是一组共 {len(papers)} 篇相关论文，请做一份对比式汇报：先总览，再逐篇讲方法与结果，最后对比与结论。"
            if len(papers) > 1
            else "这是一篇论文，请做一份组会/答辩汇报。"
        )
        base_prompt = (
            "你是学术汇报 PPT 规划助手。" + scope + "\n"
            f"共约 {n} 页（含标题页）。只使用给定资料，不得编造数据或文献。\n"
            "严格只输出 JSON 数组本身，元素结构："
            '[{"title":"页标题(<=20字)","bullets":["要点1","要点2"],"notes":"口述要点"}]\n'
            "- 第 1 页为标题页。之后按「研究问题 → 核心方法/模型 → 实验设置 → 结果 → 结论」组织。\n"
            "- 每页 4-6 个要点，每条 15-45 字，须包含具体信息（模型模块/机制、数据集、评价指标、关键结果数字）；避免空话套话。\n"
            "- notes 用 1-3 句写口头讲解，可补充细节与动机。\n\n"
            f"【论文资料】\n{source}"
        )
        for attempt in range(3):
            prompt = base_prompt
            if attempt >= 1:
                prompt += "\n再次强调：只输出 JSON 数组，不要任何解释、思考或代码块标记。"
            try:
                text = await llm.complete_answer(
                    [{"role": "user", "content": prompt}], str(uuid.uuid4()), max_tokens=6000
                )
                slides = _parse_slides(text)
            except LLMError:
                slides = []
            if slides:
                break
    if not slides:
        slides = _fallback_slides(papers, insights_list)

    filename = f"{papers[0].id[:8]}_{uuid.uuid4().hex[:6]}.pptx"
    asset_dir = os.path.join(settings.pptx_dir, "assets", filename.rsplit(".", 1)[0])
    assets = _extract_assets(papers, asset_dir)
    os.makedirs(settings.pptx_dir, exist_ok=True)
    path = os.path.join(settings.pptx_dir, filename)
    _build_pptx(papers, slides, assets, path)

    return {
        "code": 0,
        "message": "ok",
        "data": {
            "filename": filename,
            "download_url": f"/api/ppt/download/{filename}",
            "slides": slides,
            "assets": [
                {"caption": a["caption"], "page": a["page"], "paper": a["paper"], "kind": a["kind"]}
                for a in assets
            ],
            "count": len(slides) + len(assets),
            "text_slides": len(slides),
            "figure_slides": len(assets),
        },
    }


@router.get("/download/{name}")
def download_ppt(name: str) -> FileResponse:
    safe = os.path.basename(name)
    path = os.path.join(settings.pptx_dir, safe)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="file not found")
    return FileResponse(
        path,
        filename=safe,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )
