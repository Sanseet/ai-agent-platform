"""Tests the gateway's own responsibilities -- auth and rate limiting --
without a real agent-service or Redis behind it. httpx's outbound call is
replaced with a small fake client; Redis is replaced with fakeredis so
the rate limiter's real INCR/EXPIRE logic still runs against something
real, just not a live server.
"""
import fakeredis.aioredis
import pytest
from fastapi.testclient import TestClient

from app import main, rate_limit
from app.config import settings


class _FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload


class _FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json=None):
        return _FakeResponse({"echo": json, "url": url})

    async def get(self, url):
        return _FakeResponse({"url": url})


@pytest.fixture(autouse=True)
def fake_redis(monkeypatch):
    fake = fakeredis.aioredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(rate_limit, "_redis", None)
    monkeypatch.setattr(rate_limit, "get_redis", lambda: fake)
    yield fake


@pytest.fixture(autouse=True)
def fake_httpx(monkeypatch):
    monkeypatch.setattr(main.httpx, "AsyncClient", _FakeAsyncClient)


@pytest.fixture
def client():
    return TestClient(main.app)


def test_missing_api_key_rejected(client):
    resp = client.post("/query", json={"query": "hi"})
    assert resp.status_code == 401


def test_wrong_api_key_rejected(client):
    resp = client.post("/query", json={"query": "hi"}, headers={"X-API-Key": "wrong"})
    assert resp.status_code == 401


def test_valid_api_key_proxies_through(client):
    resp = client.post("/query", json={"query": "hi"}, headers={"X-API-Key": settings.API_KEY})
    assert resp.status_code == 200
    assert resp.json()["echo"] == {"query": "hi"}


def test_rate_limit_blocks_after_threshold(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 3)
    headers = {"X-API-Key": settings.API_KEY}

    for _ in range(3):
        resp = client.post("/query", json={"query": "hi"}, headers=headers)
        assert resp.status_code == 200

    resp = client.post("/query", json={"query": "hi"}, headers=headers)
    assert resp.status_code == 429
