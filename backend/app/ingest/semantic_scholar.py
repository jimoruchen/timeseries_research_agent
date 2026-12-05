"""Semantic Scholar search adapter (best-effort; rate limited)."""

import asyncio

import httpx

_BASE = "https://api.semanticscholar.org/graph/v1/paper/search"
_FIELDS = "title,abstract,year,venue,authors,citationCount,externalIds,url"
_HEADERS = {"User-Agent": "TS-Researcher/0.1"}


async def search(query: str, max_results: int = 8) -> list[dict]:
    params = {"query": query, "limit": max_results, "fields": _FIELDS}
    data = None
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=15.0, headers=_HEADERS) as client:
                resp = await client.get(_BASE, params=params)
            if resp.status_code == 429:
                await asyncio.sleep(1.5)
                continue
            resp.raise_for_status()
            data = resp.json().get("data", [])
            break
        except Exception:
            await asyncio.sleep(1.0)
    if not data:
        return []

    results: list[dict] = []
    for paper in data:
        authors = [a.get("name") for a in (paper.get("authors") or []) if a.get("name")]
        results.append(
            {
                "title": paper.get("title") or "",
                "abstract": paper.get("abstract") or "",
                "year": paper.get("year"),
                "venue": paper.get("venue") or "Semantic Scholar",
                "authors": authors,
                "citations": paper.get("citationCount"),
                "url": paper.get("url") or "",
                "external_ids": paper.get("externalIds") or {},
            }
        )
    return results
