"""BGE-M3 embedding client backed by a local TEI service.

Embeddings are self-hosted to avoid external API billing. The TEI
(text-embeddings-inference) service exposes ``POST /embed`` which accepts
``{"inputs": [...]}`` and returns a list of vectors, one per input.
"""

from typing import Sequence

import httpx

from app.config import settings


class EmbeddingError(RuntimeError):
    pass


class Embedder:
    def __init__(self) -> None:
        self.base_url = settings.embedding_base_url.rstrip("/")
        self.model = settings.embedding_model
        self.dim = settings.embedding_dim
        self.batch_size = max(1, settings.embedding_batch_size)
        self.timeout = settings.embedding_timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if settings.embedding_api_key:
            headers["Authorization"] = f"Bearer {settings.embedding_api_key}"
        return headers

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []

        vectors: list[list[float]] = []
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            for start in range(0, len(texts), self.batch_size):
                batch = list(texts[start : start + self.batch_size])
                resp = await client.post(
                    f"{self.base_url}/embed",
                    headers=self._headers(),
                    json={"inputs": batch},
                )
                if resp.status_code >= 400:
                    raise EmbeddingError(
                        f"embedding service {resp.status_code}: {resp.text[:300]}"
                    )
                data = resp.json()
                if not isinstance(data, list) or len(data) != len(batch):
                    raise EmbeddingError("unexpected embedding response shape from TEI")
                vectors.extend(data)
        return vectors

    async def embed_one(self, text: str) -> list[float]:
        result = await self.embed_texts([text])
        return result[0]

    async def health(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.base_url}/health")
            return resp.status_code == 200
        except httpx.HTTPError:
            return False


_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder
