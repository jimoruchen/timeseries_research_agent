import hashlib
import json
import os
import shutil
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.analysis import timeseries as ts
from app.config import settings
from app.db.engine import get_db
from app.db.models import Dataset, DatasetAnalysis, PreprocessRun

router = APIRouter(prefix="/datasets", tags=["datasets"])


def _allowed_formats() -> set[str]:
    return {f.strip().lower() for f in settings.allowed_dataset_formats.split(",") if f.strip()}


def _dataset_dict(ds: Dataset) -> dict:
    schema = ds.schema_json or {}
    return {
        "id": ds.id,
        "name": ds.name,
        "filename": ds.filename,
        "format": ds.format,
        "size_bytes": ds.size_bytes,
        "status": ds.status,
        "error": ds.error,
        "time_col": ds.time_col,
        "target_cols": ds.target_cols or [],
        "schema": schema,
        "created_at": ds.created_at.isoformat() if ds.created_at else None,
    }


def _load_df(ds: Dataset) -> "object":
    if not ds.path or not os.path.exists(ds.path):
        raise HTTPException(status_code=410, detail="dataset file missing")
    df, _ = ts.load_dataframe(ds.path, ds.format)
    if len(df) > settings.analysis_max_rows:
        df = df.head(settings.analysis_max_rows)
    return df


class AnalyzeRequest(BaseModel):
    kinds: list[str] | None = None


class PreprocessRequest(BaseModel):
    steps: list[dict]
    train_ratio: float = 0.8


@router.post("/upload")
async def upload_dataset(
    db: Session = Depends(get_db),
    file: UploadFile = File(...),
    name: str | None = Form(None),
    time_col: str | None = Form(None),
    target_cols: str | None = Form(None),
) -> dict:
    filename = file.filename or "dataset"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    fmt = "xlsx" if ext in ("xlsx", "xls") else ext
    if fmt not in _allowed_formats():
        raise HTTPException(status_code=400, detail=f"unsupported format: {ext}")

    data = await file.read()
    if len(data) > settings.max_dataset_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail="file too large")

    dataset_id = uuid.uuid4().hex
    os.makedirs(settings.dataset_dir, exist_ok=True)
    path = os.path.join(settings.dataset_dir, f"{dataset_id}.{ext or fmt}")
    with open(path, "wb") as fh:
        fh.write(data)

    targets = None
    if target_cols:
        try:
            targets = json.loads(target_cols)
        except ValueError:
            targets = [t.strip() for t in target_cols.split(",") if t.strip()]

    status = "ready"
    error = ""
    schema: dict = {}
    try:
        df, _ = ts.load_dataframe(path, fmt)
        sample = df.head(min(len(df), settings.analysis_max_rows))
        schema = ts.detect_schema(sample, time_col=time_col, target_cols=targets)
    except Exception as exc:  # noqa: BLE001
        status = "failed"
        error = str(exc)

    ds = Dataset(
        id=dataset_id,
        name=(name or filename.rsplit(".", 1)[0])[:255],
        filename=filename[:512],
        format=fmt,
        path=path,
        size_bytes=len(data),
        content_hash=hashlib.sha256(data).hexdigest(),
        time_col=schema.get("time_col"),
        target_cols=schema.get("target_cols"),
        schema_json=schema,
        status=status,
        error=error,
    )
    db.add(ds)
    db.commit()
    db.refresh(ds)
    return {"code": 0, "message": "ok", "data": _dataset_dict(ds)}


@router.get("")
def list_datasets(db: Session = Depends(get_db)) -> dict:
    rows = db.query(Dataset).order_by(Dataset.created_at.desc()).all()
    return {"code": 0, "message": "ok", "data": {"items": [_dataset_dict(r) for r in rows]}}


def _latest_analyses(db: Session, dataset_id: str) -> dict:
    rows = (
        db.query(DatasetAnalysis)
        .filter(DatasetAnalysis.dataset_id == dataset_id)
        .order_by(DatasetAnalysis.created_at.desc())
        .all()
    )
    latest: dict = {}
    for row in rows:
        if row.kind not in latest:
            latest[row.kind] = {
                "kind": row.kind,
                "status": row.status,
                "result": row.result,
                "error": row.error,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
    return latest


@router.get("/{dataset_id}")
def get_dataset(dataset_id: str, db: Session = Depends(get_db)) -> dict:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="dataset not found")
    data = _dataset_dict(ds)
    data["analyses"] = _latest_analyses(db, dataset_id)
    return {"code": 0, "message": "ok", "data": data}


@router.get("/{dataset_id}/preview")
def preview_dataset(dataset_id: str, rows: int = 50, db: Session = Depends(get_db)) -> dict:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="dataset not found")
    df = _load_df(ds)
    rows = max(1, min(rows, 200))
    head = df.head(rows)
    records = json.loads(head.to_json(orient="records", date_format="iso", force_ascii=False))
    return {
        "code": 0,
        "message": "ok",
        "data": {"columns": [str(c) for c in df.columns], "rows": records},
    }


@router.post("/{dataset_id}/analyze")
def analyze_dataset(dataset_id: str, req: AnalyzeRequest, db: Session = Depends(get_db)) -> dict:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="dataset not found")
    df = _load_df(ds)
    schema = ds.schema_json or ts.detect_schema(df)
    analyses = ts.analyze_all(df, schema, req.kinds)

    for kind, payload in analyses.items():
        db.query(DatasetAnalysis).filter(
            DatasetAnalysis.dataset_id == dataset_id, DatasetAnalysis.kind == kind
        ).delete()
        row = DatasetAnalysis(
            dataset_id=dataset_id,
            kind=kind,
            status="succeeded" if payload.get("ok") else "failed",
            result=payload.get("data") if payload.get("ok") else None,
            error=payload.get("error", ""),
        )
        db.add(row)
    db.commit()
    return {"code": 0, "message": "ok", "data": {"analyses": analyses}}


@router.get("/{dataset_id}/analyses")
def get_analyses(dataset_id: str, db: Session = Depends(get_db)) -> dict:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="dataset not found")
    return {"code": 0, "message": "ok", "data": {"analyses": _latest_analyses(db, dataset_id)}}


@router.post("/{dataset_id}/preprocess")
def preprocess_dataset(
    dataset_id: str, req: PreprocessRequest, db: Session = Depends(get_db)
) -> dict:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="dataset not found")
    df = _load_df(ds)
    schema = ds.schema_json or ts.detect_schema(df)

    run_id = uuid.uuid4().hex
    run = PreprocessRun(
        id=run_id,
        dataset_id=dataset_id,
        steps=req.steps,
        train_ratio=req.train_ratio,
        status="running",
    )
    try:
        out_df, applied, before, after = ts.preprocess(df, schema, req.steps, req.train_ratio)
        out_dir = os.path.join(settings.dataset_dir, dataset_id, "processed")
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, f"{run_id}.csv")
        out_df.to_csv(out_path, index=True, encoding="utf-8")
        run.applied = applied
        run.output_path = out_path
        run.before_stats = before
        run.after_stats = after
        run.status = "succeeded"
    except Exception as exc:  # noqa: BLE001
        run.status = "failed"
        run.error = str(exc)

    db.add(run)
    db.commit()
    db.refresh(run)
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "id": run.id,
            "status": run.status,
            "error": run.error,
            "applied": run.applied,
            "before_stats": run.before_stats,
            "after_stats": run.after_stats,
            "download_url": (
                f"/api/datasets/{dataset_id}/preprocess/{run.id}/download"
                if run.status == "succeeded"
                else None
            ),
        },
    }


@router.get("/{dataset_id}/preprocess/{run_id}/download")
def download_preprocessed(dataset_id: str, run_id: str, db: Session = Depends(get_db)) -> FileResponse:
    run = db.get(PreprocessRun, run_id)
    if run is None or run.dataset_id != dataset_id or not run.output_path:
        raise HTTPException(status_code=404, detail="preprocess run not found")
    if not os.path.exists(run.output_path):
        raise HTTPException(status_code=410, detail="output file missing")
    return FileResponse(run.output_path, filename=f"{dataset_id}-{run_id}.csv", media_type="text/csv")


@router.delete("/{dataset_id}")
def delete_dataset(dataset_id: str, db: Session = Depends(get_db)) -> dict:
    ds = db.get(Dataset, dataset_id)
    if ds is None:
        raise HTTPException(status_code=404, detail="dataset not found")
    file_path = ds.path
    db.query(DatasetAnalysis).filter(DatasetAnalysis.dataset_id == dataset_id).delete()
    db.query(PreprocessRun).filter(PreprocessRun.dataset_id == dataset_id).delete()
    db.delete(ds)
    db.commit()
    if file_path and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass
    processed_dir = os.path.join(settings.dataset_dir, dataset_id)
    if os.path.isdir(processed_dir):
        shutil.rmtree(processed_dir, ignore_errors=True)
    return {"code": 0, "message": "ok", "data": {"id": dataset_id}}
