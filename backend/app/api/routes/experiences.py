from fastapi import APIRouter

router = APIRouter(prefix="/experiences", tags=["experiences"])


@router.get("")
def list_experiences() -> dict:
    # Placeholder — experience memory land in module 5.
    return {"code": 0, "message": "ok", "data": {"items": []}}
