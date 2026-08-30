from typing import Any

from pydantic import BaseModel


class QueryRequest(BaseModel):
    query: str


class ToolStep(BaseModel):
    """One tool call in the agent's trace. A single-tool query produces
    exactly one of these; a chained query (e.g. "is order 4 eligible for
    a refund?") produces two or more, in the order they were called."""

    tool_name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class AgentResponse(BaseModel):
    answer: str
    # tool_used/tool_arguments/tool_result mirror the FINAL step, kept for
    # backward compatibility with single-step callers that only care "which
    # one tool answered this". `steps` is the full trace and is the field
    # to look at for anything that chained more than one tool call.
    tool_used: str
    tool_arguments: dict[str, Any]
    tool_result: dict[str, Any]
    steps: list[ToolStep]
    cache_hit: bool
    latency_ms: int


class ReportRequest(BaseModel):
    report_type: str = "sales_summary"


class ReportJobResponse(BaseModel):
    job_id: str
    status: str


class ReportStatusResponse(BaseModel):
    job_id: str
    status: str
    result: dict[str, Any] | None = None
    error_message: str | None = None
