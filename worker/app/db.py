from __future__ import annotations

import json

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.config import settings

_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        url = (
            f"mysql+pymysql://{settings.MYSQL_USER}:{settings.MYSQL_PASSWORD}"
            f"@{settings.MYSQL_HOST}:{settings.MYSQL_PORT}/{settings.MYSQL_DB}"
        )
        _engine = create_engine(url, pool_size=3, max_overflow=2, pool_pre_ping=True)
    return _engine


def create_report_row(job_id: str, report_type: str) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO reports (job_id, report_type, status) VALUES (:job_id, :report_type, 'queued')"
            ),
            {"job_id": job_id, "report_type": report_type},
        )


def mark_running(job_id: str) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("UPDATE reports SET status = 'running' WHERE job_id = :job_id"), {"job_id": job_id})


def mark_done(job_id: str, result: dict) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE reports SET status = 'done', result_json = :result, finished_at = NOW() "
                "WHERE job_id = :job_id"
            ),
            {"job_id": job_id, "result": json.dumps(result)},
        )


def mark_failed(job_id: str, error_message: str) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE reports SET status = 'failed', error_message = :error_message, finished_at = NOW() "
                "WHERE job_id = :job_id"
            ),
            {"job_id": job_id, "error_message": error_message[:500]},
        )
