from fastapi import APIRouter

router = APIRouter(prefix="/repro", tags=["repro"])


@router.get("/cases")
def list_repro_cases() -> dict:
    # Placeholder — env detection & reproduction guide land in module 6.
    return {"code": 0, "message": "ok", "data": {"items": []}}
