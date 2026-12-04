import re
from dataclasses import dataclass, field
from pathlib import Path

import fitz  # PyMuPDF


@dataclass
class Section:
    name: str
    page: int
    text: str


@dataclass
class ParsedPaper:
    title: str
    authors: str
    year: int | None
    venue: str
    text: str
    sections: list[Section] = field(default_factory=list)


_YEAR_RE = re.compile(r"(19|20)\d{2}")


def _guess_year(text: str, meta: dict) -> int | None:
    for candidate in (meta.get("creationDate"), meta.get("modDate")):
        if candidate:
            m = _YEAR_RE.search(str(candidate))
            if m:
                return int(m.group(0))
    m = _YEAR_RE.search(text[:5000])
    return int(m.group(0)) if m else None


def parse_pdf(path: str | Path) -> ParsedPaper:
    doc = fitz.open(path)
    try:
        meta = doc.metadata or {}
        pages_text = [page.get_text("text") or "" for page in doc]
        full_text = "\n".join(pages_text)

        title = (meta.get("title") or "").strip()
        authors = (meta.get("author") or "").strip()
        if not title:
            for line in full_text.splitlines():
                line = line.strip()
                if line:
                    title = line[:512]
                    break
        year = _guess_year(full_text, meta)

        sections: list[Section] = []
        toc = doc.get_toc(simple=True) or []
        if toc:
            entries = sorted(toc, key=lambda e: e[2] or 1)
            for idx, (_level, name, start_page) in enumerate(entries):
                start = max(1, int(start_page or 1))
                end = int(entries[idx + 1][2]) - 1 if idx + 1 < len(entries) else len(pages_text)
                if end < start:
                    end = start
                chunk_text = "\n".join(pages_text[p - 1] for p in range(start, end + 1) if 0 <= p - 1 < len(pages_text))
                if chunk_text.strip():
                    sections.append(Section(name=(name or "").strip()[:256], page=start, text=chunk_text))
        if not sections:
            sections = [Section(name="body", page=i + 1, text=t) for i, t in enumerate(pages_text) if t.strip()]

        return ParsedPaper(
            title=title or Path(path).stem,
            authors=authors,
            year=year,
            venue="",
            text=full_text,
            sections=sections,
        )
    finally:
        doc.close()
