from fastapi import APIRouter

router = APIRouter(prefix="/experiments", tags=["experiments"])


@router.get("")
def list_experiments() -> dict:
    # Placeholder — experiment import & reporter analysis land in module 4.
    return {"code": 0, "message": "ok", "data": {"items": []}}
