"""Agent-service's own thin MySQL helper.

This duplicates a few lines from mcp-tool-server/app/db.py rather than
importing a shared package. In a real microservices setup each service
has its own repo/deploy pipeline; a shared internal library adds a
versioning and coordinated-deploy problem that isn't worth taking on for
20 lines of connection code. Worth naming as a deliberate tradeoff, not
an oversight, if asked in an interview.
"""
from __future__ import annotations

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
        _engine = create_engine(url, pool_size=5, max_overflow=5, pool_pre_ping=True)
    return _engine


def log_agent_query(user_query: str, tool_selected: str, tool_args: dict, cache_hit: bool, latency_ms: int) -> None:
    import json

    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO agent_query_log (user_query, tool_selected, tool_args, cache_hit, latency_ms)
                VALUES (:user_query, :tool_selected, :tool_args, :cache_hit, :latency_ms)
                """
            ),
            {
                "user_query": user_query,
                "tool_selected": tool_selected,
                "tool_args": json.dumps(tool_args),
                "cache_hit": cache_hit,
                "latency_ms": latency_ms,
            },
        )


def create_report_row(job_id: str, report_type: str) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO reports (job_id, report_type, status) VALUES (:job_id, :report_type, 'queued')"
            ),
            {"job_id": job_id, "report_type": report_type},
        )


def get_report(job_id: str) -> dict | None:
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT job_id, status, result_json, error_message FROM reports WHERE job_id = :job_id"),
            {"job_id": job_id},
        ).fetchone()
        return dict(row._mapping) if row else None
