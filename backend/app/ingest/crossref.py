"""Crossref metadata enrichment (free; no full text)."""

import difflib
import re

import httpx

_BASE = "https://api.crossref.org"
_HEADERS = {"User-Agent": "TS-Researcher/0.1 (mailto:research@example.com)"}


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()


def _map(item: dict) -> dict:
    year = None
    for key in ("published-print", "published-online", "issued"):
        parts = (item.get(key) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            year = parts[0][0]
            break
    venue = (item.get("container-title") or [""])[0]
    authors = []
    for author in item.get("author", []):
        name = " ".join(x for x in [author.get("given"), author.get("family")] if x)
        if name:
            authors.append(name)
    return {
        "doi": item.get("DOI"),
        "title": (item.get("title") or [""])[0],
        "venue": venue,
        "year": year,
        "authors": authors,
        "citations": item.get("is-referenced-by-count"),
    }


async def lookup(title: str | None = None, doi: str | None = None) -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=20.0, headers=_HEADERS) as client:
            if doi:
                resp = await client.get(f"{_BASE}/works/{doi}")
                if resp.status_code == 200:
                    return _map(resp.json()["message"])
            elif title:
                resp = await client.get(
                    f"{_BASE}/works", params={"query.bibliographic": title, "rows": 1}
                )
                if resp.status_code == 200:
                    items = resp.json().get("message", {}).get("items", [])
                    if items:
                        mapped = _map(items[0])
                        # Guard against fuzzy false positives (e.g. years/titles).
                        if _similarity(title, mapped.get("title", "")) >= 0.6:
                            return mapped
    except (httpx.HTTPError, ValueError, KeyError):
        return None
    return None
