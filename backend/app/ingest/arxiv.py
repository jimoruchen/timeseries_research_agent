"""arXiv source adapter: fetch metadata (Atom) and download PDFs."""

import os
import re
import xml.etree.ElementTree as ET

import httpx

ARXIV_API = "https://export.arxiv.org/api/query"
_NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def _text(node, tag: str) -> str:
    child = node.find(tag, _NS)
    return (child.text or "").strip() if child is not None else ""


def _parse(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    entries: list[dict] = []
    for entry in root.findall("a:entry", _NS):
        raw_id = _text(entry, "a:id")
        if not raw_id:
            continue
        arxiv_id = re.sub(r"v\d+$", "", raw_id.rsplit("/", 1)[-1])
        authors = [
            (a.find("a:name", _NS).text or "").strip()
            for a in entry.findall("a:author", _NS)
            if a.find("a:name", _NS) is not None
        ]
        pdf_url = ""
        for link in entry.findall("a:link", _NS):
            if link.get("title") == "pdf" or link.get("type") == "application/pdf":
                pdf_url = link.get("href", "")
        primary = entry.find("arxiv:primary_category", _NS)
        category = primary.get("term", "") if primary is not None else ""
        published = _text(entry, "a:published")
        year = int(published[:4]) if published[:4].isdigit() else None
        entries.append(
            {
                "arxiv_id": arxiv_id,
                "title": " ".join(_text(entry, "a:title").split()),
                "summary": " ".join(_text(entry, "a:summary").split()),
                "authors": authors,
                "year": year,
                "pdf_url": pdf_url or f"https://arxiv.org/pdf/{arxiv_id}",
                "category": category,
            }
        )
    return entries


async def search(
    query: str | None = None, arxiv_id: str | None = None, max_results: int = 5
) -> list[dict]:
    params: dict[str, str] = {"max_results": str(max_results)}
    if arxiv_id:
        params["id_list"] = arxiv_id
    elif query:
        params["search_query"] = f"all:{query}"
        params["sortBy"] = "relevance"
    else:
        return []
    async with httpx.AsyncClient(timeout=40.0, headers={"User-Agent": "TS-Researcher/0.1"}) as client:
        resp = await client.get(ARXIV_API, params=params)
    resp.raise_for_status()
    return _parse(resp.text)


async def download_pdf(url: str, dest_dir: str, name: str) -> str:
    os.makedirs(dest_dir, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    path = os.path.join(dest_dir, f"{safe}.pdf")
    async with httpx.AsyncClient(
        timeout=90.0, follow_redirects=True, headers={"User-Agent": "TS-Researcher/0.1"}
    ) as client:
        resp = await client.get(url)
    resp.raise_for_status()
    with open(path, "wb") as fh:
        fh.write(resp.content)
    return path
