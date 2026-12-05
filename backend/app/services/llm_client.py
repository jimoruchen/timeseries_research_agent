"""LLM client for the OpenCode Go channel (Anthropic-compatible Messages API).

This talks the Anthropic Messages protocol, which is what the OpenCode Go
inference endpoint expects. Requests must include the OpenCode plugin header
and a per-conversation session id, otherwise the endpoint rejects them.
"""

import json
from typing import AsyncIterator

import httpx

from app.config import settings


class LLMError(RuntimeError):
    pass


def _extract_text(data: dict) -> str:
    blocks = data.get("content") or []
    texts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
    text = "".join(texts).strip()
    if text:
        return text
    # Fall back to the reasoning block so callers still get a usable answer.
    thinking = "".join(
        b.get("thinking", "") for b in blocks if isinstance(b, dict) and b.get("type") == "thinking"
    )
    return thinking.strip()


class LLMClient:
    def __init__(self) -> None:
        self.base_url = settings.llm_base_url.rstrip("/")
        self.model = settings.llm_model
        self.api_key = settings.llm_api_key
        self.timeout = settings.llm_timeout

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _headers(self, session_id: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
            "x-opencode-plugin": settings.llm_plugin_header,
            "x-opencode-session": session_id,
        }

    def _payload(self, messages: list[dict], max_tokens: int | None, stream: bool) -> dict:
        return {
            "model": self.model,
            "max_tokens": max_tokens or settings.llm_max_tokens,
            "messages": messages,
            "stream": stream,
        }

    async def complete(self, messages: list[dict], session_id: str, max_tokens: int | None = None) -> str:
        payload = self._payload(messages, max_tokens, stream=False)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{self.base_url}/v1/messages", headers=self._headers(session_id), json=payload
            )
        if resp.status_code >= 400:
            raise LLMError(f"Upstream {resp.status_code}: {resp.text[:500]}")
        return _extract_text(resp.json())

    async def complete_answer(
        self, messages: list[dict], session_id: str, max_tokens: int | None = None
    ) -> str:
        """Like complete(), but never returns reasoning and auto-continues if truncated."""
        convo = list(messages)
        collected = ""
        for step in range(5):
            payload = self._payload(convo, max_tokens, stream=False)
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    f"{self.base_url}/v1/messages", headers=self._headers(session_id), json=payload
                )
            if resp.status_code >= 400:
                raise LLMError(f"Upstream {resp.status_code}: {resp.text[:500]}")
            data = resp.json()
            blocks = data.get("content") or []
            chunk = "".join(
                b.get("text", "")
                for b in blocks
                if isinstance(b, dict) and b.get("type") == "text"
            ).strip()
            stop = data.get("stop_reason")

            if chunk:
                collected += chunk if not collected else "\n" + chunk

            if stop != "max_tokens":
                if collected:
                    return collected
                if any(isinstance(b, dict) and b.get("type") == "thinking" for b in blocks):
                    raise LLMError(
                        "模型只返回了推理内容而没有正文（可能 token 预算不足导致正文被截断），请重试。"
                    )
                raise LLMError("模型未返回内容。")

            # Truncated by token limit: continue from where it stopped.
            if not chunk and not collected:
                raise LLMError("模型仅返回推理内容（max_tokens 截断），请重试。")
            if step == 4:
                break
            convo = convo + [
                {"role": "assistant", "content": collected},
                {
                    "role": "user",
                    "content": "请从上面正文的截断处无缝续写剩余内容，只输出后续正文；不要重复已写内容，不要添加解释。继续遵守：引用用 [n]、Markdown、不得编造。",
                },
            ]
        return collected

    async def stream(
        self, messages: list[dict], session_id: str, max_tokens: int | None = None
    ) -> AsyncIterator[str]:
        payload = self._payload(messages, max_tokens, stream=True)
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST", f"{self.base_url}/v1/messages", headers=self._headers(session_id), json=payload
            ) as resp:
                if resp.status_code >= 400:
                    body = await resp.aread()
                    raise LLMError(f"Upstream {resp.status_code}: {body.decode(errors='ignore')[:500]}")
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[len("data:") :].strip()
                    if data == "[DONE]":
                        break
                    try:
                        event = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    etype = event.get("type")
                    if etype == "content_block_delta":
                        delta = event.get("delta") or {}
                        if delta.get("type") == "text_delta":
                            yield delta.get("text", "")
                    elif etype == "message_stop":
                        break


_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    global _client
    if _client is None:
        _client = LLMClient()
    return _client
