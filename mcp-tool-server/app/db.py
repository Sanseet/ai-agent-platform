"""Thin MySQL connection helper.

We use SQLAlchemy's engine + connection pool rather than opening a raw
pymysql connection per call. In a fresher project it's tempting to skip
pooling, but it's the one production concern that's genuinely one line
of extra setup here (SQLAlchemy does it for us) and it's worth being able
to explain in an interview: "connections are pooled, not opened per
request".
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


def run_query(sql: str, params: dict | None = None) -> list[dict]:
    """Run a parameterized SELECT and return rows as plain dicts.

    Every caller in tools/database_tool.py passes a fixed, whitelisted
    SQL string plus a params dict -- callers never build SQL by string
    concatenation, so this function is not a general-purpose "run
    anything" backdoor.
    """
    engine = get_engine()
    with engine.connect() as conn:
        result = conn.execute(text(sql), params or {})
        return [dict(row._mapping) for row in result]


def run_write(sql: str, params: dict | None = None) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text(sql), params or {})
