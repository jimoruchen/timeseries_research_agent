"""Lightweight, idempotent column migrations for existing MySQL tables.

``Base.metadata.create_all`` only creates missing tables; it does not alter
existing ones. This adds newly introduced columns to ``papers`` on startup.
"""

import logging

from sqlalchemy import text

from app.db.engine import engine

logger = logging.getLogger(__name__)

PAPER_COLUMNS = {
    "source_type": "VARCHAR(32) NOT NULL DEFAULT 'upload'",
    "external_id": "VARCHAR(255) NULL",
    "content_hash": "VARCHAR(64) NULL",
    "license": "VARCHAR(128) NULL",
}


def ensure_paper_columns() -> None:
    try:
        with engine.begin() as conn:
            existing = {
                row[0]
                for row in conn.execute(
                    text(
                        "SELECT COLUMN_NAME FROM information_schema.columns "
                        "WHERE table_schema = DATABASE() AND table_name = 'papers'"
                    )
                )
            }
            if not existing:
                return
            for column, ddl in PAPER_COLUMNS.items():
                if column not in existing:
                    conn.execute(text(f"ALTER TABLE papers ADD COLUMN {column} {ddl}"))
                    logger.info("added papers.%s", column)
    except Exception as exc:  # noqa: BLE001
        logger.warning("ensure_paper_columns skipped: %s", exc)
