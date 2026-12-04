"""Ingestion and retrieval orchestration for the RAG knowledge base."""

import logging
import time
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.db.engine import SessionLocal
from app.db.models import IngestJob, Paper, PaperChunk, PaperInsights, RetrievalLog, new_id
from app.rag.chunker import chunk_sections
from app.rag.embedder import get_embedder
from app.rag.insights import extract_insights
from app.rag.keyword import get_bm25_index
from app.rag.metadata import extract_metadata
from app.rag.milvus_store import get_milvus_store
from app.rag.parser import parse_pdf
from app.rag.prompts import build_messages
from app.rag.reranker import rerank

logger = logging.getLogger(__name__)

_bm25_dirty = True


def mark_index_dirty() -> None:
    global _bm25_dirty
    _bm25_dirty = True


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _build_expr(filters: dict | None) -> str | None:
    """Only year range is pushed to Milvus; venue/models/datasets are post-filtered."""
    if not filters:
        return None
    parts: list[str] = []
    if filters.get("year_gte") is not None:
        parts.append(f"year >= {int(filters['year_gte'])}")
    if filters.get("year_lte") is not None:
        parts.append(f"year <= {int(filters['year_lte'])}")
    return " and ".join(parts) if parts else None


def _matches_filters(doc: dict, filters: dict | None) -> bool:
    if not filters:
        return True
    venue = (filters.get("venue") or "").strip().lower()
    if venue and venue not in (doc.get("venue") or "").lower():
        return False
    models = [m.strip().lower() for m in (filters.get("models") or []) if m and m.strip()]
    if models and not any(m in (doc.get("models") or "").lower() for m in models):
        return False
    datasets = [d.strip().lower() for d in (filters.get("datasets") or []) if d and d.strip()]
    if datasets and not any(d in (doc.get("datasets") or "").lower() for d in datasets):
        return False
    return True


async def ingest_paper(paper_id: str) -> None:
    db = SessionLocal()
    job = IngestJob(
        id=new_id(), paper_id=paper_id, stage="parse", status="running", started_at=_now()
    )
    db.add(job)
    db.commit()
    try:
        paper = db.get(Paper, paper_id)
        if paper is None:
            raise ValueError("paper not found")

        paper.status = "parsing"
        db.commit()

        parsed = parse_pdf(paper.file_path)
        meta = extract_metadata(parsed.text)
        paper.title = paper.title or parsed.title
        paper.authors = paper.authors or parsed.authors
        paper.year = paper.year or parsed.year
        paper.venue = paper.venue or (meta["venues"][0] if meta["venues"] else "")
        paper.meta = {
            **(paper.meta or {}),
            "models": meta["models"],
            "datasets": meta["datasets"],
            "venues": meta["venues"],
        }
        job.stage = "insights"
        db.commit()

        insights: dict | None = None
        try:
            insights = await extract_insights(parsed.text)
            db.merge(
                PaperInsights(
                    paper_id=paper_id,
                    model_name=str(insights.get("model_name") or "")[:128],
                    model_full_name=str(insights.get("model_full_name") or "")[:256],
                    research_problem=str(insights.get("research_problem") or ""),
                    core_method=str(insights.get("core_method") or ""),
                    innovations=insights.get("innovations") or [],
                    model_architecture=str(insights.get("model_architecture") or ""),
                    datasets=insights.get("datasets") or [],
                    metrics=insights.get("metrics") or [],
                    experimental_setup=str(insights.get("experimental_setup") or ""),
                    venue=str(insights.get("venue") or "")[:255],
                    status="succeeded",
                )
            )
            if not paper.venue and insights.get("venue"):
                paper.venue = str(insights["venue"])[:255]
            db.commit()
        except Exception as exc:  # noqa: BLE001
            logger.warning("insight extraction failed for %s: %s", paper_id, exc)
            db.rollback()
            try:
                db.merge(PaperInsights(paper_id=paper_id, status="failed", error=str(exc)[:500]))
                db.commit()
            except Exception:  # noqa: BLE001
                db.rollback()

        model_list = list(meta["models"])
        if insights and insights.get("model_name") and insights["model_name"] not in model_list:
            model_list = [insights["model_name"], *model_list]
        dataset_list = (insights or {}).get("datasets") or meta["datasets"]
        models_str = ",".join(model_list)[:512]
        datasets_str = ",".join(dataset_list)[:512]
        job.stage = "split"
        db.commit()

        chunks = chunk_sections(parsed.sections, settings.chunk_size, settings.chunk_overlap)
        if not chunks:
            raise ValueError("no chunks produced from PDF")

        paper.status = "embedding"
        job.stage = "embed"
        db.commit()

        embedder = get_embedder()
        vectors = await embedder.embed_texts([c.text for c in chunks])
        if len(vectors) != len(chunks):
            raise ValueError("embedding count mismatch")

        store = get_milvus_store()
        store.delete_paper(paper_id)

        db.query(PaperChunk).filter(PaperChunk.paper_id == paper_id).delete()
        rows: list[dict] = []
        for chunk, vector in zip(chunks, vectors):
            chunk_id = f"{paper_id}:{chunk.chunk_index}"
            db.add(
                PaperChunk(
                    id=chunk_id,
                    paper_id=paper_id,
                    chunk_index=chunk.chunk_index,
                    section=chunk.section,
                    page=chunk.page,
                    text=chunk.text,
                )
            )
            rows.append(
                {
                    "pk": chunk_id,
                    "paper_id": paper_id,
                    "chunk_index": int(chunk.chunk_index),
                    "section": chunk.section or "",
                    "page": int(chunk.page or 0),
                    "title": paper.title or "",
                    "year": int(paper.year or 0),
                    "venue": paper.venue or "",
                    "models": models_str,
                    "datasets": datasets_str,
                    "text": chunk.text,
                    "embedding": vector,
                }
            )
        db.commit()

        store.upsert_chunks(rows)
        mark_index_dirty()

        paper.status = "ready"
        job.stage = "done"
        job.status = "succeeded"
        job.finished_at = _now()
        db.commit()
        logger.info("ingested paper %s with %d chunks", paper_id, len(chunks))
    except Exception as exc:  # noqa: BLE001
        logger.exception("ingest failed for paper %s", paper_id)
        db.rollback()
        try:
            paper = db.get(Paper, paper_id)
            if paper is not None:
                paper.status = "failed"
            job = db.get(IngestJob, job.id)
            if job is not None:
                job.status = "failed"
                job.error = str(exc)[:1000]
                job.finished_at = _now()
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
    finally:
        db.close()


def _paper_info(paper: Paper | None) -> tuple[str, str, str, str]:
    if paper is None:
        return "", "", "", ""
    meta = paper.meta or {}
    return (
        paper.title or "",
        paper.venue or "",
        ",".join(meta.get("models", [])),
        ",".join(meta.get("datasets", [])),
    )


def _ensure_bm25(db: Session) -> None:
    global _bm25_dirty
    index = get_bm25_index()
    if not _bm25_dirty and index.ready:
        return
    papers = {p.id: p for p in db.query(Paper).all()}
    docs: list[dict] = []
    for row in db.query(PaperChunk).all():
        title, venue, models_s, datasets_s = _paper_info(papers.get(row.paper_id))
        docs.append(
            {
                "id": row.id,
                "paper_id": row.paper_id,
                "section": row.section,
                "page": row.page,
                "text": row.text,
                "title": title,
                "venue": venue,
                "models": models_s,
                "datasets": datasets_s,
            }
        )
    index.build(docs)
    _bm25_dirty = False


async def retrieve(
    db: Session, query: str, top_k: int, filters: dict | None = None
) -> list[dict]:
    started = time.perf_counter()
    embedder = get_embedder()
    query_vector = await embedder.embed_one(query)

    store = get_milvus_store()
    expr = _build_expr(filters)
    dense = store.search(query_vector, settings.rag_recall_k, expr)

    _ensure_bm25(db)
    keyword = get_bm25_index().search(query, settings.rag_recall_k)

    # Reciprocal Rank Fusion over dense + keyword results.
    k = settings.rag_rrf_k
    scores: dict[str, float] = {}
    by_id: dict[str, dict] = {}
    for rank, doc in enumerate(dense):
        did = doc["id"]
        scores[did] = scores.get(did, 0.0) + 1.0 / (k + rank + 1)
        by_id[did] = doc
    for rank, doc in enumerate(keyword):
        did = doc["id"]
        scores[did] = scores.get(did, 0.0) + 1.0 / (k + rank + 1)
        by_id.setdefault(did, doc)

    fused = sorted(by_id.values(), key=lambda d: scores[d["id"]], reverse=True)
    fused = [doc for doc in fused if _matches_filters(doc, filters)]

    if settings.rerank_base_url:
        final = await rerank(query, fused, max(top_k, settings.rag_rerank_top_n))
        final = final[:top_k]
    else:
        final = fused[:top_k]

    sources = [
        {
            "id": d.get("id"),
            "paper_id": d.get("paper_id"),
            "title": d.get("title", ""),
            "section": d.get("section", ""),
            "page": d.get("page", 0),
            "year": d.get("year", 0),
            "venue": d.get("venue", ""),
            "models": d.get("models", ""),
            "datasets": d.get("datasets", ""),
            "text": d.get("text", ""),
            "score": round(float(d.get("rerank_score", scores.get(d["id"], 0.0))), 6),
        }
        for d in final
    ]

    latency_ms = int((time.perf_counter() - started) * 1000)
    db.add(
        RetrievalLog(
            id=new_id(),
            query=query,
            top_k=top_k,
            latency_ms=latency_ms,
            results={"sources": sources},
        )
    )
    db.commit()
    return sources


async def refresh_insights(paper_id: str) -> None:
    """Re-run only the LLM structured extraction for an existing paper."""
    db = SessionLocal()
    try:
        paper = db.get(Paper, paper_id)
        if paper is None:
            return
        parsed = parse_pdf(paper.file_path)
        insights = await extract_insights(parsed.text)
        db.merge(
            PaperInsights(
                paper_id=paper_id,
                model_name=str(insights.get("model_name") or "")[:128],
                model_full_name=str(insights.get("model_full_name") or "")[:256],
                research_problem=str(insights.get("research_problem") or ""),
                core_method=str(insights.get("core_method") or ""),
                innovations=insights.get("innovations") or [],
                model_architecture=str(insights.get("model_architecture") or ""),
                datasets=insights.get("datasets") or [],
                metrics=insights.get("metrics") or [],
                experimental_setup=str(insights.get("experimental_setup") or ""),
                venue=str(insights.get("venue") or "")[:255],
                status="succeeded",
            )
        )
        if not paper.venue and insights.get("venue"):
            paper.venue = str(insights["venue"])[:255]
        db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("refresh_insights failed for %s: %s", paper_id, exc)
        db.rollback()
        try:
            db.merge(PaperInsights(paper_id=paper_id, status="failed", error=str(exc)[:500]))
            db.commit()
        except Exception:  # noqa: BLE001
            db.rollback()
    finally:
        db.close()


__all__ = ["ingest_paper", "retrieve", "mark_index_dirty", "build_messages", "refresh_insights"]
