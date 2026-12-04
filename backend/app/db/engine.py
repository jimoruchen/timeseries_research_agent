import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)

engine = create_engine(
    settings.mysql_dsn,
    pool_pre_ping=True,
    pool_recycle=3600,
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    # Import models so they are registered on Base.metadata.
    from app.db import models  # noqa: F401

    try:
        Base.metadata.create_all(bind=engine)
        from app.db.migrations import ensure_paper_columns

        ensure_paper_columns()
        logger.info("database tables ensured")
    except Exception as exc:  # pragma: no cover - startup resilience
        logger.warning("database init skipped: %s", exc)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
