import hashlib
import html
import os
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import settings
from app.db.engine import get_db
from app.db.models import Paper, PaperChunk, PaperInsights
from app.ingest import arxiv, crossref
from app.rag.milvus_store import get_milvus_store
from app.rag.pipeline import ingest_paper, mark_index_dirty, refresh_insights

router = APIRouter(prefix="/papers", tags=["papers"])


def _decode(text: str | None) -> str:
    return html.unescape(text or "")


def _paper_dict(paper: Paper, model_name: str = "") -> dict:
    return {
        "id": paper.id,
        "title": _decode(paper.title),
        "authors": _decode(paper.authors),
        "year": paper.year,
        "venue": _decode(paper.venue),
        "model_name": _decode(model_name),
        "status": paper.status,
        "created_at": paper.created_at.isoformat() if paper.created_at else None,
    }


def _insights_dict(insights: PaperInsights | None) -> dict | None:
    if insights is None:
        return None
    return {
        "model_name": insights.model_name,
        "model_full_name": insights.model_full_name,
        "research_problem": insights.research_problem,
        "core_method": insights.core_method,
        "innovations": insights.innovations or [],
        "model_architecture": insights.model_architecture,
        "datasets": insights.datasets or [],
        "metrics": insights.metrics or [],
        "experimental_setup": insights.experimental_setup,
        "venue": insights.venue,
        "status": insights.status,
    }


@router.post("/upload")
async def upload_paper(
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    file: UploadFile = File(...),
) -> dict:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="File too large.")

    digest = hashlib.sha256(data).hexdigest()
    existing = db.query(Paper).filter(Paper.content_hash == digest).first()
    if existing is not None:
        return {
            "code": 0,
            "message": "ok",
            "data": {"id": existing.id, "status": existing.status, "deduplicated": True},
        }

    os.makedirs(settings.upload_dir, exist_ok=True)
    paper_id = uuid.uuid4().hex
    path = os.path.join(settings.upload_dir, f"{paper_id}.pdf")
    with open(path, "wb") as fh:
        fh.write(data)

    paper = Paper(
        id=paper_id,
        title="",
        file_path=path,
        status="pending",
        source_type="upload",
        content_hash=digest,
    )
    db.add(paper)
    db.commit()
    db.refresh(paper)

    background.add_task(ingest_paper, paper_id)
    return {"code": 0, "message": "ok", "data": {"id": paper_id, "status": paper.status}}


class ArxivRequest(BaseModel):
    arxiv_id: str | None = None
    query: str | None = None
    max_results: int = 5


@router.post("/arxiv")
async def ingest_arxiv(
    req: ArxivRequest,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict:
    try:
        entries = await arxiv.search(
            query=req.query, arxiv_id=req.arxiv_id, max_results=max(1, min(req.max_results, 20))
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"arXiv fetch failed: {exc}") from exc
    if not entries:
        return {"code": 0, "message": "ok", "data": {"created": [], "skipped": []}}

    created = []
    skipped = []
    for entry in entries:
        existing = db.query(Paper).filter(Paper.external_id == entry["arxiv_id"]).first()
        if existing is not None:
            skipped.append({"arxiv_id": entry["arxiv_id"], "paper_id": existing.id, "reason": "exists"})
            continue
        try:
            path = await arxiv.download_pdf(
                entry["pdf_url"], settings.upload_dir, f"arxiv_{entry['arxiv_id']}"
            )
        except Exception as exc:  # noqa: BLE001
            skipped.append({"arxiv_id": entry["arxiv_id"], "reason": f"download failed: {exc}"})
            continue

        venue = "arXiv"
        meta: dict = {"arxiv": entry, "abstract": entry.get("summary", "")}
        cr = await crossref.lookup(title=entry["title"])
        if cr:
            meta["crossref"] = cr
            if cr.get("venue"):
                venue = cr["venue"]

        paper = Paper(
            id=uuid.uuid4().hex,
            title=entry["title"],
            authors=", ".join(entry["authors"]),
            year=entry.get("year"),
            venue=venue,
            source_url=f"https://arxiv.org/abs/{entry['arxiv_id']}",
            file_path=path,
            source_type="arxiv",
            external_id=entry["arxiv_id"],
            status="pending",
            meta=meta,
        )
        db.add(paper)
        db.commit()
        db.refresh(paper)
        background.add_task(ingest_paper, paper.id)
        created.append({"arxiv_id": entry["arxiv_id"], "paper_id": paper.id, "title": entry["title"]})

    return {"code": 0, "message": "ok", "data": {"created": created, "skipped": skipped}}


@router.post("/{paper_id}/enrich")
async def enrich_paper(paper_id: str, db: Session = Depends(get_db)) -> dict:
    paper = db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="paper not found")
    meta = paper.meta or {}
    doi = meta.get("crossref", {}).get("doi") if isinstance(meta.get("crossref"), dict) else None
    data = await crossref.lookup(title=paper.title, doi=doi)
    if not data:
        return {"code": 0, "message": "not found", "data": None}
    if not paper.venue and data.get("venue"):
        paper.venue = str(data["venue"])[:255]
    if not paper.year and data.get("year"):
        paper.year = data["year"]
    meta["crossref"] = data
    paper.meta = meta
    db.commit()
    return {"code": 0, "message": "ok", "data": data}


@router.get("")
def list_papers(db: Session = Depends(get_db)) -> dict:
    papers = db.query(Paper).order_by(Paper.created_at.desc()).all()
    insights = {row.paper_id: row for row in db.query(PaperInsights).all()}
    items = [
        _paper_dict(p, (insights.get(p.id).model_name if insights.get(p.id) else ""))
        for p in papers
    ]
    return {"code": 0, "message": "ok", "data": {"items": items}}


@router.get("/{paper_id}")
def get_paper(paper_id: str, db: Session = Depends(get_db)) -> dict:
    paper = db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="paper not found")
    insights = db.get(PaperInsights, paper_id)
    data = _paper_dict(paper, insights.model_name if insights else "")
    data["insights"] = _insights_dict(insights)
    return {"code": 0, "message": "ok", "data": data}


@router.post("/{paper_id}/ingest")
def reingest_paper(
    paper_id: str,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict:
    paper = db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="paper not found")
    paper.status = "pending"
    db.commit()
    background.add_task(ingest_paper, paper_id)
    return {"code": 0, "message": "ok", "data": {"id": paper_id, "status": "pending"}}


@router.post("/{paper_id}/insights")
def regenerate_insights(
    paper_id: str,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict:
    paper = db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="paper not found")
    background.add_task(refresh_insights, paper_id)
    return {"code": 0, "message": "ok", "data": {"id": paper_id, "status": "pending"}}


@router.delete("/{paper_id}")
def delete_paper(paper_id: str, db: Session = Depends(get_db)) -> dict:
    paper = db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="paper not found")
    file_path = paper.file_path
    db.query(PaperChunk).filter(PaperChunk.paper_id == paper_id).delete()
    db.query(PaperInsights).filter(PaperInsights.paper_id == paper_id).delete()
    db.delete(paper)
    db.commit()
    try:
        get_milvus_store().delete_paper(paper_id)
    except Exception:  # noqa: BLE001
        pass
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass
    mark_index_dirty()
    return {"code": 0, "message": "ok", "data": {"id": paper_id}}
