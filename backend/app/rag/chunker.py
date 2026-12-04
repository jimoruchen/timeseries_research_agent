from dataclasses import dataclass

from app.rag.parser import Section


@dataclass
class Chunk:
    chunk_index: int
    section: str
    page: int
    text: str


_SKIP_SECTION_PREFIXES = ("references", "bibliography", "acknowledg")


def _skip_section(name: str) -> bool:
    lowered = name.strip().lower()
    return any(lowered.startswith(prefix) for prefix in _SKIP_SECTION_PREFIXES)


def chunk_sections(sections: list[Section], chunk_size: int = 1000, overlap: int = 150) -> list[Chunk]:
    if chunk_size <= 0:
        chunk_size = 1000
    if overlap < 0 or overlap >= chunk_size:
        overlap = min(150, max(0, chunk_size // 5))

    chunks: list[Chunk] = []
    index = 0
    for section in sections:
        text = (section.text or "").strip()
        if not text or _skip_section(section.name):
            continue
        if len(text) <= chunk_size:
            chunks.append(Chunk(index, section.name, section.page, text))
            index += 1
            continue

        start = 0
        length = len(text)
        while start < length:
            end = min(start + chunk_size, length)
            piece = text[start:end].strip()
            if piece:
                chunks.append(Chunk(index, section.name, section.page, piece))
                index += 1
            if end >= length:
                break
            next_start = end - overlap
            if next_start <= start:
                next_start = end
            start = next_start

    return chunks
