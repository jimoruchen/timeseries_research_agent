from datetime import datetime, timezone

from fastapi import APIRouter

from app.config import settings

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "time": datetime.now(timezone.utc).isoformat(),
        },
    }
