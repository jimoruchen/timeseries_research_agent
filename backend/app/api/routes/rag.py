import json
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db.engine import get_db
from app.rag import prompts
from app.rag.pipeline import retrieve
from app.services.llm_client import LLMError, get_llm_client

router = APIRouter(prefix="/rag", tags=["rag"])


class RagFilters(BaseModel):
    year_gte: int | None = None
    year_lte: int | None = None
    venue: str | None = None
    models: list[str] | None = None
    datasets: list[str] | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = 5
    filters: RagFilters | None = None


class QueryRequest(SearchRequest):
    stream: bool = False


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/search")
async def rag_search(req: SearchRequest, db: Session = Depends(get_db)) -> dict:
    filters = req.filters.model_dump() if req.filters else None
    sources = await retrieve(db, req.query, req.top_k, filters)
    return {"code": 0, "message": "ok", "data": {"sources": sources}}


@router.post("/query")
async def rag_query(req: QueryRequest, db: Session = Depends(get_db)):
    filters = req.filters.model_dump() if req.filters else None
    sources = await retrieve(db, req.query, req.top_k, filters)
    llm = get_llm_client()

    if not sources:
        answer = "知识库中未找到相关内容，请先上传相关论文后再试。"
        if req.stream:
            async def empty_stream():
                yield _sse({"delta": answer})
                yield _sse({"done": True})

            return StreamingResponse(empty_stream(), media_type="text/event-stream")
        return {"code": 0, "message": "ok", "data": {"answer": answer, "sources": []}}

    messages = prompts.build_messages(req.query, sources)

    if not req.stream:
        if not llm.configured:
            return {"code": 0, "message": "ok", "data": {"answer": "LLM 未配置，无法生成回答。", "sources": sources}}
        answer = await llm.complete(messages, str(uuid.uuid4()))
        return {"code": 0, "message": "ok", "data": {"answer": answer, "sources": sources}}

    async def stream():
        yield _sse({"sources": sources})
        if not llm.configured:
            yield _sse({"error": "LLM 未配置，无法生成回答。"})
            return
        try:
            async for delta in llm.stream(messages, str(uuid.uuid4())):
                yield _sse({"delta": delta})
            yield _sse({"done": True})
        except LLMError as exc:
            yield _sse({"error": str(exc)})

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
