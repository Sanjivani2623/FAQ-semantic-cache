"""Task 8a: GET /api/v1/health.

Deliberately dependency-free: the health check must answer without touching
the embedding model, ChromaDB, Gemini, or the request log.
"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)  # no `with`: startup (model warmup) not needed


def test_health_returns_ok():
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_health_rejects_non_get_methods():
    assert client.post("/api/v1/health").status_code == 405


def test_unknown_route_is_404():
    assert client.get("/api/v1/does-not-exist").status_code == 404


def test_api_is_mounted_under_v1_prefix_only():
    assert client.get("/health").status_code == 404
