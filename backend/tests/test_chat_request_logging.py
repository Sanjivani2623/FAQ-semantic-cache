"""Task 7b tests: /chat writes a request-log row for every request.

cache_service.lookup and llm_service.generate_answer are stubbed, so these
run with no Chroma index, no Gemini call, and no network. (The real-model,
real-index path is exercised by scripts/verify_request_logging.py.) The log
DB is a pytest temp file. TestClient runs FastAPI background tasks before
returning, so rows can be asserted right after the POST.
"""
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.database import request_log
from app.main import app
from app.services import cache_service
from app.services.cache_eligibility import query_sensitivity_kind
from app.services.cache_service import CacheLookupResult, ThresholdDecision
from app.services.llm_service import LLMAnswer, llm_service
from app.services.vector_search import SearchResult

client = TestClient(app)  # no `with`: startup (model warmup) not needed here


@pytest.fixture(autouse=True)
def isolated_log(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "request_log_db_path", str(tmp_path / "t.db"))
    monkeypatch.setattr(settings, "cache_store_generated", False)  # no Chroma writes


def _candidate(sim=0.95, cid="FAQ-001", source="faq"):
    return SearchResult(
        id=cid, similarity=sim, document="How can I track my order?",
        metadata={"answer": "Use the Orders tab.", "category": "order_tracking",
                  "source": source},
    )


def _stub_lookup(monkeypatch, *, hit, candidates, negation_blocked=False, ms=12.0):
    match = candidates[0] if (hit and candidates) else None
    decision = ThresholdDecision(
        query_text="q", threshold=0.87, candidates=candidates,
        is_hit=hit, match=match, negation_blocked=negation_blocked,
    )
    monkeypatch.setattr(
        cache_service, "lookup", lambda q, **kw: CacheLookupResult(decision, ms)
    )


def _stub_llm(monkeypatch, **kw):
    defaults = dict(answer="Generated answer text for the user.",
                    used_near_miss_context=False, near_miss_id=None,
                    error=None, latency_ms=300.0,
                    prompt_tokens=40, completion_tokens=20)
    defaults.update(kw)
    monkeypatch.setattr(
        llm_service, "generate_answer", lambda *a, **k: LLMAnswer(**defaults)
    )


def _only_row():
    rows = request_log.recent()
    assert len(rows) == 1
    return rows[0]


def test_hit_is_logged(monkeypatch):
    _stub_lookup(monkeypatch, hit=True, candidates=[_candidate()])
    resp = client.post("/api/v1/chat", json={"query": "where is my parcel status"})
    assert resp.status_code == 200 and resp.json()["cache_hit"] is True
    row = _only_row()
    assert row["cache_hit"] == 1 and row["origin"] == "chat"
    assert row["matched_id"] == "FAQ-001" and row["matched_source"] == "faq"
    assert row["top_candidate_id"] == "FAQ-001"
    assert row["top_similarity"] == pytest.approx(0.95)
    assert row["threshold"] == pytest.approx(0.87)
    assert row["llm_latency_ms"] is None and row["prompt_tokens"] is None
    assert row["total_latency_ms"] == pytest.approx(12.0)
    assert row["query_text"] == "where is my parcel status"


def test_hit_on_generated_entry_records_cache_source(monkeypatch):
    _stub_lookup(monkeypatch, hit=True,
                 candidates=[_candidate(cid="CACHE-abc", source="cache")])
    client.post("/api/v1/chat", json={"query": "some generic question"})
    assert _only_row()["matched_source"] == "cache"


def test_miss_is_logged_with_tokens_and_top_candidate(monkeypatch):
    _stub_lookup(monkeypatch, hit=False, candidates=[_candidate(sim=0.84)])
    _stub_llm(monkeypatch)
    resp = client.post("/api/v1/chat", json={"query": "airspeed of a swallow"})
    assert resp.status_code == 200 and resp.json()["cache_hit"] is False
    row = _only_row()
    assert row["cache_hit"] == 0 and row["matched_id"] is None
    assert row["top_candidate_id"] == "FAQ-001"       # kept even on a miss
    assert row["top_similarity"] == pytest.approx(0.84)
    assert row["prompt_tokens"] == 40 and row["completion_tokens"] == 20
    assert row["llm_latency_ms"] == pytest.approx(300.0)
    assert row["not_stored_reason"] == "store_disabled"
    assert row["total_latency_ms"] >= 312.0            # lookup + llm (+ store)


def test_llm_error_is_logged_and_response_still_200(monkeypatch):
    _stub_lookup(monkeypatch, hit=False, candidates=[])
    _stub_llm(monkeypatch, answer=None, error="TimeoutError: boom",
              prompt_tokens=None, completion_tokens=None)
    resp = client.post("/api/v1/chat", json={"query": "anything at all"})
    assert resp.status_code == 200
    row = _only_row()
    assert row["llm_error"] == "TimeoutError: boom"
    assert row["prompt_tokens"] is None
    assert row["top_candidate_id"] is None and row["top_similarity"] is None


def test_negation_block_is_logged(monkeypatch):
    _stub_lookup(monkeypatch, hit=False, candidates=[_candidate(sim=0.91)],
                 negation_blocked=True)
    _stub_llm(monkeypatch)
    client.post("/api/v1/chat", json={"query": "I cannot cancel my order"})
    row = _only_row()
    assert row["negation_blocked"] == 1 and row["cache_hit"] == 0
    assert row["top_similarity"] == pytest.approx(0.91)


@pytest.mark.parametrize("query", [
    "my order OD1234567 is late",
    "call me on 9876543210 about my refund",
    "mail me at someone@example.com please",
    "I ordered yesterday and it has not arrived",
])
def test_sensitive_query_text_is_redacted_but_row_is_kept(monkeypatch, query):
    _stub_lookup(monkeypatch, hit=False, candidates=[])
    _stub_llm(monkeypatch)
    resp = client.post("/api/v1/chat", json={"query": query})
    assert resp.status_code == 200
    row = _only_row()
    assert row["query_text"] is None          # redacted
    assert row["cache_hit"] == 0              # metrics still recorded


def test_sensitive_query_redacted_on_hit_path_too(monkeypatch):
    _stub_lookup(monkeypatch, hit=True, candidates=[_candidate()])
    client.post("/api/v1/chat", json={"query": "order 98765432 status"})
    assert _only_row()["query_text"] is None


def test_logging_failure_does_not_break_chat(tmp_path, monkeypatch):
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("x")
    monkeypatch.setattr(settings, "request_log_db_path", str(blocker / "x.db"))
    _stub_lookup(monkeypatch, hit=True, candidates=[_candidate()])
    resp = client.post("/api/v1/chat", json={"query": "how do I track my order"})
    assert resp.status_code == 200 and resp.json()["cache_hit"] is True


def test_summary_reflects_logged_requests(monkeypatch):
    _stub_lookup(monkeypatch, hit=True, candidates=[_candidate()])
    client.post("/api/v1/chat", json={"query": "first generic question"})
    client.post("/api/v1/chat", json={"query": "second generic question"})
    _stub_lookup(monkeypatch, hit=False, candidates=[_candidate(sim=0.8)])
    _stub_llm(monkeypatch)
    client.post("/api/v1/chat", json={"query": "third generic question"})
    s = request_log.summary()
    assert s["total_requests"] == 3 and s["cache_hits"] == 2
    assert s["llm_calls_made"] == 1 and s["llm_calls_avoided"] == 2
    assert s["hit_rate"] == pytest.approx(2 / 3)


# --- query_sensitivity_kind (the redaction predicate) ---------------------

@pytest.mark.parametrize("text", [
    "How can I track my order?",
    "Can I cancel my order?",
    "Where can I check my parcel status?",
    "मेरा ऑर्डर कहाँ है?",
    "order ka status kya hai",
])
def test_generic_queries_are_not_flagged(text):
    assert query_sensitivity_kind(text) is None


@pytest.mark.parametrize("text", [
    "my order OD1234567 is late",
    "number 9876543210",
    "pay via name@okbank",
    "refund of Rs 500 please",
    "it came yesterday",
])
def test_specific_or_pii_queries_are_flagged(text):
    assert query_sensitivity_kind(text) is not None


def test_email_kind_is_reported():
    assert query_sensitivity_kind("write to a.b@example.com") == "email"
