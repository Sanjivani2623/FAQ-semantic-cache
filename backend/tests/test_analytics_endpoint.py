"""Task 7c tests: GET /api/v1/analytics/summary.

Rows are written with request_log.log_request() directly (or via /chat with
a stubbed lookup/LLM for the one end-to-end test), against a temp log DB.
No embedding model, Chroma index, or Gemini involved.
"""
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.database.request_log import RequestLogRecord, log_request
from app.main import app
from app.services import cache_service
from app.services.cache_service import CacheLookupResult, ThresholdDecision
from app.services.llm_service import LLMAnswer, llm_service
from app.services.vector_search import SearchResult

URL = "/api/v1/analytics/summary"
client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_log(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "request_log_db_path", str(tmp_path / "t.db"))
    monkeypatch.setattr(settings, "cache_store_generated", False)


def _hit(total=10.0, **kw):
    return RequestLogRecord(cache_hit=True, threshold=0.87,
                            lookup_latency_ms=total, total_latency_ms=total, **kw)


def _miss(total=500.0, llm=480.0, **kw):
    return RequestLogRecord(cache_hit=False, threshold=0.87,
                            lookup_latency_ms=total - llm, llm_latency_ms=llm,
                            total_latency_ms=total, **kw)


def test_empty_log_returns_nulls_not_zeros():
    resp = client.get(URL)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_requests"] == 0 and body["cache_hits"] == 0
    assert body["hit_rate"] is None            # not 0.0 - there is no rate yet
    assert body["avg_total_latency_ms"] is None
    assert body["p95_total_latency_ms"] is None
    assert body["total_prompt_tokens"] is None
    assert body["requests_with_token_data"] == 0


def test_values_match_logged_rows():
    for _ in range(3):
        log_request(_hit(total=10.0))
    log_request(_miss(total=500.0, llm=480.0, prompt_tokens=40, completion_tokens=20))
    log_request(_miss(total=300.0, llm=280.0, llm_error="TimeoutError: x"))
    body = client.get(URL).json()
    assert body["total_requests"] == 5
    assert body["cache_hits"] == 3 and body["cache_misses"] == 2
    assert body["hit_rate"] == pytest.approx(0.6)
    assert body["llm_calls_made"] == 2 and body["llm_calls_avoided"] == 3
    assert body["avg_hit_latency_ms"] == pytest.approx(10.0)
    assert body["avg_miss_latency_ms"] == pytest.approx(400.0)
    assert body["avg_total_latency_ms"] == pytest.approx(166.0)
    assert body["p95_total_latency_ms"] == pytest.approx(500.0)  # ceil(.95*5)=5th
    assert body["total_prompt_tokens"] == 40
    assert body["total_completion_tokens"] == 20
    assert body["requests_with_token_data"] == 1


def test_only_chat_origin_is_reported():
    log_request(_hit())
    log_request(_hit(origin="eval"))
    log_request(_miss(origin="benchmark"))
    assert client.get(URL).json()["total_requests"] == 1


def test_returns_503_when_log_unavailable(tmp_path, monkeypatch):
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("x")
    monkeypatch.setattr(settings, "request_log_db_path", str(blocker / "x.db"))
    resp = client.get(URL)
    assert resp.status_code == 503
    assert "unavailable" in resp.json()["detail"].lower()


def test_response_has_exactly_the_documented_fields():
    body = client.get(URL).json()
    assert set(body) == {
        "total_requests", "cache_hits", "cache_misses", "hit_rate",
        "llm_calls_made", "llm_calls_avoided", "avg_total_latency_ms",
        "p95_total_latency_ms", "avg_lookup_latency_ms", "avg_llm_latency_ms",
        "avg_hit_latency_ms", "avg_miss_latency_ms", "total_prompt_tokens",
        "total_completion_tokens", "requests_with_token_data",
    }


def test_endpoint_is_registered_in_openapi():
    paths = client.get("/openapi.json").json()["paths"]
    assert URL in paths and "get" in paths[URL]


def test_end_to_end_chat_then_summary(monkeypatch):
    """Two hits and a miss through the real /chat route -> summary reflects them."""
    cand = SearchResult(id="FAQ-001", similarity=0.95, document="How can I track my order?",
                        metadata={"answer": "Use Orders.", "category": "order_tracking",
                                  "source": "faq"})

    def stub_lookup(hit):
        decision = ThresholdDecision(query_text="q", threshold=0.87, candidates=[cand],
                                     is_hit=hit, match=cand if hit else None)
        monkeypatch.setattr(cache_service, "lookup",
                            lambda q, **kw: CacheLookupResult(decision, 12.0))

    stub_lookup(True)
    client.post("/api/v1/chat", json={"query": "first generic question"})
    client.post("/api/v1/chat", json={"query": "second generic question"})
    stub_lookup(False)
    monkeypatch.setattr(llm_service, "generate_answer", lambda *a, **k: LLMAnswer(
        answer="Generated answer text.", used_near_miss_context=False,
        near_miss_id=None, error=None, latency_ms=300.0,
        prompt_tokens=40, completion_tokens=20))
    client.post("/api/v1/chat", json={"query": "third generic question"})

    body = client.get(URL).json()
    assert body["total_requests"] == 3 and body["cache_hits"] == 2
    assert body["llm_calls_made"] == 1 and body["llm_calls_avoided"] == 2
    assert body["total_prompt_tokens"] == 40
