
from __future__ import annotations

import asyncio

from app import db, mcp_client


def generate_sales_report(job_id: str) -> None:
    db.mark_running(job_id)
    try:
        result_json = asyncio.run(mcp_client.call_tool("db_get_sales_summary", {}))
        import json

        result = json.loads(result_json)
        db.mark_done(job_id, result)
    except Exception as exc:  # noqa: BLE001 - a job-failure path should never crash the worker process
        db.mark_failed(job_id, str(exc))
        raise
