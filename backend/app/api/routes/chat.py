import json
import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.services.llm_client import LLMError, get_llm_client

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    session_id: str | None = None
    stream: bool = True
    max_tokens: int | None = None


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("")
async def chat(req: ChatRequest):
    client = get_llm_client()
    if not client.configured:
        raise HTTPException(status_code=503, detail="LLM_API_KEY is not configured on the server.")

    session_id = req.session_id or str(uuid.uuid4())
    messages = [m.model_dump() for m in req.messages]

    if not req.stream:
        try:
            reply = await client.complete(messages, session_id, req.max_tokens)
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {
            "code": 0,
            "message": "ok",
            "data": {"reply": reply, "model": settings.llm_model, "session_id": session_id},
        }

    async def event_stream():
        yield _sse({"session_id": session_id})
        try:
            async for delta in client.stream(messages, session_id, req.max_tokens):
                yield _sse({"delta": delta})
            yield _sse({"done": True})
        except LLMError as exc:
            yield _sse({"error": str(exc)})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
