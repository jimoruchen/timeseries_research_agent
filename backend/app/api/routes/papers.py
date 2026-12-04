import os
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import settings
from app.db.engine import get_db
from app.db.models import Paper, PaperChunk, PaperInsights
from app.rag.milvus_store import get_milvus_store
from app.rag.pipeline import ingest_paper, mark_index_dirty, refresh_insights

router = APIRouter(prefix="/papers", tags=["papers"])


def _paper_dict(paper: Paper, model_name: str = "") -> dict:
    return {
        "id": paper.id,
        "title": paper.title,
        "authors": paper.authors,
        "year": paper.year,
        "venue": paper.venue,
        "model_name": model_name,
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

    os.makedirs(settings.upload_dir, exist_ok=True)
    paper_id = uuid.uuid4().hex
    path = os.path.join(settings.upload_dir, f"{paper_id}.pdf")
    with open(path, "wb") as fh:
        fh.write(data)

    paper = Paper(id=paper_id, title="", file_path=path, status="pending")
    db.add(paper)
    db.commit()
    db.refresh(paper)

    background.add_task(ingest_paper, paper_id)
    return {"code": 0, "message": "ok", "data": {"id": paper_id, "status": paper.status}}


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
