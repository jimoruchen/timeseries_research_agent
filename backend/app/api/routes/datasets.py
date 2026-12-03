from fastapi import APIRouter

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.get("")
def list_datasets() -> dict:
    # Placeholder — dataset ingestion & MCP analysis land in module 2.
    return {"code": 0, "message": "ok", "data": {"items": []}}
