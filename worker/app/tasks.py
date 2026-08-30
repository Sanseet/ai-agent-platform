"""The background job the RQ worker executes.

Why this is a background job at all, instead of just answering
synchronously like the other tool calls: it's the one operation in this
project that plausibly does more than a single fast lookup -- a real
"sales report" might scan a lot of rows, hit multiple tools, or get
emailed out. Modeling it as enqueue-now / poll-for-result is the standard
shape for that kind of work, and it's the piece of the platform that
demonstrates async task processing rather than just request/response.

RQ (Redis Queue) was chosen over Celery deliberately: Celery's broker +
result-backend + worker-pool configuration is real complexity that a
fresher project doesn't need to take on to demonstrate "background job
processing". RQ needs only Redis (already in the stack for caching) and
a worker process -- one dependency, one moving part, and the tradeoff
(no multi-broker support, simpler retry semantics) doesn't matter at
this scale.
"""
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
