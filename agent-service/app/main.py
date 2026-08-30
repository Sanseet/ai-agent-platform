import uuid

from fastapi import FastAPI, HTTPException
from redis import Redis
from rq import Queue

from app import agent, db
from app.config import settings
from app.models import (
    AgentResponse,
    QueryRequest,
    ReportJobResponse,
    ReportRequest,
    ReportStatusResponse,
)

app = FastAPI(title="Agent Service", version="1.0.0")

_report_queue: Queue | None = None


def get_report_queue() -> Queue:
    global _report_queue
    if _report_queue is None:
        conn = Redis.from_url(settings.REDIS_URL)
        _report_queue = Queue("reports", connection=conn)
    return _report_queue


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "agent_mode": settings.AGENT_MODE}


@app.post("/query", response_model=AgentResponse)
async def query(request: QueryRequest) -> AgentResponse:
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="query must not be empty")

    response = await agent.handle_query(request.query)

    try:
        # tool_selected records the full chain ("db_get_order_status,
        # search_knowledge_base" for a 2-step query), not just the final
        # tool -- that's the part worth being able to see later when
        # debugging why the agent answered the way it did.
        db.log_agent_query(
            user_query=request.query,
            tool_selected=",".join(step.tool_name for step in response.steps),
            tool_args={"steps": [step.model_dump() for step in response.steps]},
            cache_hit=response.cache_hit,
            latency_ms=response.latency_ms,
        )
    except Exception:
        # Audit logging must never take down a user-facing request.
        # In production this would increment a metric / alert instead of
        # silently passing.
        pass

    return response


@app.post("/reports", response_model=ReportJobResponse)
def create_report(request: ReportRequest) -> ReportJobResponse:
    job_id = str(uuid.uuid4())
    db.create_report_row(job_id, request.report_type)

    queue = get_report_queue()
    queue.enqueue("app.tasks.generate_sales_report", job_id, job_id=job_id)

    return ReportJobResponse(job_id=job_id, status="queued")


@app.get("/reports/{job_id}", response_model=ReportStatusResponse)
def get_report(job_id: str) -> ReportStatusResponse:
    row = db.get_report(job_id)
    if row is None:
        raise HTTPException(status_code=404, detail="report not found")

    import json

    result = json.loads(row["result_json"]) if row["result_json"] else None
    return ReportStatusResponse(
        job_id=row["job_id"],
        status=row["status"],
        result=result,
        error_message=row["error_message"],
    )
