from __future__ import annotations

import pathlib

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from app.config import settings
from app.rate_limit import is_allowed

app = FastAPI(title="API Gateway", version="1.0.0")

STATIC_DIR = pathlib.Path(__file__).parent / "static"


async def _authenticate(x_api_key: str | None) -> str:
    if x_api_key != settings.API_KEY:
        raise HTTPException(status_code=401, detail="invalid or missing X-API-Key")
    return x_api_key


@app.get("/")
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}

@app.post("/query")
async def proxy_query(request: Request, x_api_key: str | None = Header(default=None)) -> JSONResponse:
    await _authenticate(x_api_key)
    allowed, count = await is_allowed(x_api_key)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"rate limit exceeded ({count}/{settings.RATE_LIMIT_PER_MINUTE} per minute)")

    body = await request.json()
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{settings.AGENT_SERVICE_URL}/query", json=body)
    return JSONResponse(content=resp.json(), status_code=resp.status_code)


@app.post("/reports")
async def proxy_create_report(request: Request, x_api_key: str | None = Header(default=None)) -> JSONResponse:
    await _authenticate(x_api_key)
    allowed, count = await is_allowed(x_api_key)
    if not allowed:
        raise HTTPException(status_code=429, detail=f"rate limit exceeded ({count}/{settings.RATE_LIMIT_PER_MINUTE} per minute)")

    body = await request.json()
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(f"{settings.AGENT_SERVICE_URL}/reports", json=body)
    return JSONResponse(content=resp.json(), status_code=resp.status_code)


@app.get("/reports/{job_id}")
async def proxy_get_report(job_id: str, x_api_key: str | None = Header(default=None)) -> JSONResponse:
    await _authenticate(x_api_key)

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(f"{settings.AGENT_SERVICE_URL}/reports/{job_id}")
    return JSONResponse(content=resp.json(), status_code=resp.status_code)
