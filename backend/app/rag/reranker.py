"""Optional BGE reranker via a local TEI service (POST /rerank).

When ``RERANK_BASE_URL`` is empty, reranking is skipped and the input order
is preserved. TEI returns a list of ``{"index": i, "score": s}`` items.
"""

import httpx

from app.config import settings


# Keep rerank requests small (TEI max client batch is 32; CPU inference is slow).
MAX_RERANK_CANDIDATES = 16


async def rerank(query: str, documents: list[dict], top_n: int) -> list[dict]:
    if not settings.rerank_base_url or not documents:
        return documents[:top_n]

    candidates = documents[:MAX_RERANK_CANDIDATES]
    url = settings.rerank_base_url.rstrip("/") + "/rerank"
    payload = {"query": query, "texts": [d.get("text", "") for d in candidates]}
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, json=payload)
        if resp.status_code >= 400:
            return documents[:top_n]
        data = resp.json()
    except (httpx.HTTPError, ValueError):
        return documents[:top_n]

    items = data if isinstance(data, list) else data.get("results", [])
    reranked: list[dict] = []
    for item in items:
        idx = item.get("index")
        if idx is None or idx >= len(candidates):
            continue
        doc = dict(candidates[idx])
        doc["rerank_score"] = item.get("score")
        reranked.append(doc)
    return reranked[:top_n] if reranked else documents[:top_n]
