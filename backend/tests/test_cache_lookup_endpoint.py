"""POST /api/v1/cache/lookup: the read-only decision the Chat Playground uses.

Real embedding model and a THROWAWAY ChromaDB index (conftest.isolated_faq_index),
like test_cache_endpoints.py. Gemini is made to explode if it is ever called:
the whole point of this endpoint is that it never reaches Gemini, never writes
a cache entry and never writes a request-log row.
"""
import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import cache_service
from app.services.llm_service import llm_service
from app.services.vector_search import SearchResult

client = TestClient(app)  # no `with`: startup would touch the active index

URL = "/api/v1/cache/lookup"
FAQ_COUNT = 30


@pytest.fixture(autouse=True)
def _isolated_and_no_gemini(isolated_faq_index, monkeypatch):
    fis_module = importlib.import_module("app.services.faq_index_service")
    assert fis_module._CHROMA_DIR.name != "chroma_db", "dev index is active!"
    assert isolated_faq_index.count() == FAQ_COUNT
    cache_service.clear()

    def _boom(*args, **kwargs):
        raise AssertionError("Gemini must never be called by /cache/lookup")

    monkeypatch.setattr(llm_service, "generate_answer", _boom)
    yield
    cache_service.clear()


def test_hit_returns_the_cached_answer_and_decision_fields():
    resp = client.post(URL, json={"query": "How can I track my order?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["query"] == "How can I track my order?"
    assert body["cache_hit"] is True
    assert body["matched_id"] == "FAQ-001"
    assert body["answer"]
    assert body["top_similarity"] >= settings.similarity_threshold
    assert body["threshold"] == settings.similarity_threshold
    assert body["min_top_margin"] == settings.min_top_margin
    assert body["negation_blocked"] is False
    assert body["margin_blocked"] is False
    assert body["lookup_latency_ms"] > 0
    assert body["candidates"][0]["id"] == "FAQ-001"
    assert body["candidates"][0]["source"] == "faq"
    assert body["candidates"][0]["similarity"] == body["top_similarity"]


def test_miss_has_no_answer_or_match_but_still_reports_the_top_candidate():
    resp = client.post(URL, json={"query": "What is the airspeed of a laden swallow?"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["cache_hit"] is False
    assert body["answer"] is None
    assert body["matched_id"] is None
    assert body["top_similarity"] is not None
    assert body["top_similarity"] < settings.similarity_threshold
    assert 1 <= len(body["candidates"]) <= 3


def test_lookup_has_no_side_effects():
    before = client.get("/api/v1/cache/stats").json()
    client.post(URL, json={"query": "What is the airspeed of a laden swallow?"})
    client.post(URL, json={"query": "How can I track my order?"})
    after = client.get("/api/v1/cache/stats").json()
    assert after == before
    assert after["generated_entries"] == 0
    # No request-log row (the log db is a per-test temp file; nothing should
    # have created it).
    assert not Path(settings.request_log_db_path).exists()


def test_blocked_flags_are_passed_through(monkeypatch):
    """The negation and margin flags come straight from the decision."""

    def fake_lookup(query_text, **kwargs):
        cand = SearchResult(
            id="FAQ-007",
            similarity=0.91,
            document="Can I cancel my order after placing it?",
            metadata={"source": "faq", "category": "order_cancellation", "answer": "x"},
        )
        decision = cache_service.ThresholdDecision(
            query_text=query_text,
            threshold=0.87,
            candidates=[cand],
            is_hit=False,
            match=None,
            negation_blocked=True,
            margin_blocked=False,
        )
        return cache_service.CacheLookupResult(decision=decision, lookup_latency_ms=1.5)

    monkeypatch.setattr(cache_service, "lookup", fake_lookup)
    body = client.post(URL, json={"query": "I cannot cancel my order"}).json()
    assert body["cache_hit"] is False
    assert body["negation_blocked"] is True
    assert body["margin_blocked"] is False
    assert body["answer"] is None and body["matched_id"] is None
    assert body["top_similarity"] == 0.91
    assert body["candidates"][0]["category"] == "order_cancellation"
    assert body["lookup_latency_ms"] == 1.5


@pytest.mark.parametrize("query", ["", "   ", "x" * 501])
def test_invalid_queries_are_rejected_like_chat(query):
    assert client.post(URL, json={"query": query}).status_code == 422
