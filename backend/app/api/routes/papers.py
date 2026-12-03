from fastapi import APIRouter

router = APIRouter(prefix="/papers", tags=["papers"])


@router.get("")
def list_papers() -> dict:
    # Placeholder — paper ingestion & RAG retrieval land in module 1.
    return {"code": 0, "message": "ok", "data": {"items": []}}
