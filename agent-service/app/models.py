from typing import Any

from pydantic import BaseModel


class QueryRequest(BaseModel):
    query: str


class ToolStep(BaseModel):
    tool_name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


class AgentResponse(BaseModel):
    answer: str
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
