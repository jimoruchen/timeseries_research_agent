from fastapi import APIRouter

router = APIRouter(prefix="/agent", tags=["agent"])


@router.get("/runs")
def list_runs() -> dict:
    # Placeholder — LangGraph orchestration lands in a later phase.
    return {"code": 0, "message": "ok", "data": {"items": []}}
