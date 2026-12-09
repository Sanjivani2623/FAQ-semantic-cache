"""Day 3 Task 2: POST /api/v1/evaluate.

Runs against the isolated throwaway FAQ index (never backend/data/chroma_db)
and an isolated request-log/eval DB (conftest's autouse
_isolate_request_log). No Gemini calls anywhere in this path - the endpoint
only calls evaluation.benchmark.run_benchmark(), which never touches
llm_service or cache_service.insert().

The default-body test runs the REAL, full 100-query evaluation_queries.json
at 3 repetitions (the literal documented defaults) - this is the slowest
test in the suite (a few hundred real CPU embed+search calls), but it is
the only way to actually verify those defaults end-to-end.
"""
import importlib

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)  # no `with`: startup would touch the active index


@pytest.fixture(autouse=True)
def _isolated(isolated_faq_index):
    fis_module = importlib.import_module("app.services.faq_index_service")
    assert fis_module._CHROMA_DIR.name != "chroma_db", "dev index is active!"
    yield


def test_evaluate_custom_thresholds_and_repetitions():
    response = client.post(
        "/api/v1/evaluate", json={"thresholds": [0.87], "repetitions": 1}
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["thresholds"]) == 1
    assert body["thresholds"][0]["threshold"] == 0.87
    assert body["run_conditions"]["repetitions"] == 1
    assert body["run_id"] is not None


def test_evaluate_rejects_empty_thresholds():
    response = client.post("/api/v1/evaluate", json={"thresholds": []})
    assert response.status_code == 422


def test_evaluate_rejects_out_of_range_threshold():
    response = client.post("/api/v1/evaluate", json={"thresholds": [1.5]})
    assert response.status_code == 422


def test_evaluate_rejects_zero_repetitions():
    response = client.post("/api/v1/evaluate", json={"repetitions": 0})
    assert response.status_code == 422


def test_evaluate_response_includes_latency_and_run_conditions():
    response = client.post(
        "/api/v1/evaluate", json={"thresholds": [0.87], "repetitions": 1}
    )
    body = response.json()
    assert body["latency"]["avg_embed_ms"] > 0
    assert body["latency"]["samples"] == 100  # 1 rep * 100 real eval queries
    assert body["run_conditions"]["embedding_model"]
    assert body["run_conditions"]["platform"]
    assert body["run_conditions"]["dataset_size"] == 100


def test_evaluate_default_body_uses_five_thresholds_and_three_reps():
    # Exercises the literal documented defaults end-to-end: the full real
    # 100-query set, 3 repetitions, the five default thresholds. Slowest
    # test in the suite by a wide margin - see module docstring.
    response = client.post("/api/v1/evaluate", json={})
    assert response.status_code == 200
    body = response.json()
    assert len(body["thresholds"]) == 5
    assert body["run_conditions"]["repetitions"] == 3
    assert body["run_conditions"]["dataset_size"] == 100
    assert body["latency"]["samples"] == 300  # 3 reps * 100 queries
