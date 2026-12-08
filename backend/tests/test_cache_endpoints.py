"""Task 8b: the four cache management endpoints, plus the write-back loop.

Runs against a THROWAWAY ChromaDB index (conftest.isolated_faq_index: the 30
real FAQs, built fresh in a temp dir), never the dev index - these tests
insert, delete and clear entries, and clear would otherwise wipe the
developer's real runtime cache. This replaces the pytest-less
scripts/verify_cache_endpoints.py (which stays in place, but nothing runs it
automatically).

Gemini is stubbed; the embedding model and ChromaDB are real, so the
end-to-end test genuinely proves "miss -> stored -> next ask is a hit".
"""
import importlib

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import cache_service
from app.services.cache_eligibility import check_eligibility
from app.services.llm_service import LLMAnswer, llm_service

client = TestClient(app)  # no `with`: startup would touch the active index

FAQ_COUNT = 30


@pytest.fixture(autouse=True)
def _isolated_and_clean(isolated_faq_index):
    fis_module = importlib.import_module("app.services.faq_index_service")
    # Safety guard: refuse to run (and so never clear()) against the dev index.
    assert fis_module._CHROMA_DIR.name != "chroma_db", "dev index is active!"
    assert isolated_faq_index.count() == FAQ_COUNT
    cache_service.clear()
    yield
    cache_service.clear()


def _insert(question, answer="A generated answer.", ttl_seconds=None):
    return cache_service.insert(question, answer, "generated", "en",
                                ttl_seconds=ttl_seconds)


# --- DELETE /cache/entries/{id} ----------------------------------------------

def test_delete_generated_entry(isolated_faq_index):
    eid = _insert("Throwaway question A?")
    resp = client.delete(f"/api/v1/cache/entries/{eid}")
    assert resp.status_code == 200
    assert resp.json() == {"deleted": True, "entry_id": eid}
    ids = {e["id"] for e in client.get("/api/v1/cache/entries").json()["entries"]}
    assert eid not in ids


def test_delete_same_id_twice_is_404_the_second_time():
    eid = _insert("Throwaway question B?")
    assert client.delete(f"/api/v1/cache/entries/{eid}").status_code == 200
    second = client.delete(f"/api/v1/cache/entries/{eid}")
    assert second.status_code == 404
    assert eid in second.json()["detail"]


def test_delete_faq_is_forbidden_and_leaves_corpus_intact(isolated_faq_index):
    resp = client.delete("/api/v1/cache/entries/FAQ-001")
    assert resp.status_code == 403
    assert "FAQ" in resp.json()["detail"]
    assert isolated_faq_index.count() == FAQ_COUNT


def test_delete_unknown_id_is_404():
    resp = client.delete("/api/v1/cache/entries/CACHE-doesnotexist")
    assert resp.status_code == 404


# --- POST /cache/clear ----------------------------------------------------------

def test_clear_removes_only_generated_entries(isolated_faq_index):
    _insert("Throwaway question C?")
    _insert("Throwaway question D?")
    resp = client.post("/api/v1/cache/clear")
    assert resp.status_code == 200
    assert resp.json() == {"deleted": 2}
    assert isolated_faq_index.count() == FAQ_COUNT          # FAQs untouched
    assert client.get("/api/v1/cache/stats").json()["generated_entries"] == 0


def test_clear_is_idempotent():
    _insert("Throwaway question E?")
    assert client.post("/api/v1/cache/clear").json() == {"deleted": 1}
    assert client.post("/api/v1/cache/clear").json() == {"deleted": 0}


def test_clear_on_faq_only_cache_deletes_nothing(isolated_faq_index):
    assert client.post("/api/v1/cache/clear").json() == {"deleted": 0}
    assert isolated_faq_index.count() == FAQ_COUNT


def test_clear_rejects_get():
    assert client.get("/api/v1/cache/clear").status_code == 405


# --- GET /cache/entries ------------------------------------------------------------

def test_entries_default_lists_faqs_and_generated():
    assert client.get("/api/v1/cache/entries").json()["count"] == FAQ_COUNT
    _insert("Throwaway question F?")
    body = client.get("/api/v1/cache/entries").json()
    assert body["count"] == FAQ_COUNT + 1 and len(body["entries"]) == FAQ_COUNT + 1


def test_entries_source_cache_returns_generated_only_with_full_fields():
    eid = _insert("Throwaway question G?", answer="Answer G.")
    body = client.get("/api/v1/cache/entries", params={"source": "cache"}).json()
    assert body["count"] == 1
    entry = body["entries"][0]
    assert entry["id"] == eid
    assert entry["question"] == "Throwaway question G?"
    assert entry["answer"] == "Answer G."
    assert entry["category"] == "generated"
    assert entry["language"] == "en"
    assert entry["source"] == "cache"
    assert entry["created_at"] is not None and entry["expires_at"] is not None
    assert entry["expired"] is False


def test_entries_source_faq_returns_corpus_without_ttl_fields():
    _insert("Throwaway question H?")
    body = client.get("/api/v1/cache/entries", params={"source": "faq"}).json()
    assert body["count"] == FAQ_COUNT
    for e in body["entries"]:
        assert e["source"] == "faq"
        assert e["created_at"] is None and e["expires_at"] is None
        assert e["expired"] is False
        assert e["id"].startswith("FAQ-")


def test_entries_flags_expired_entries_but_still_lists_them():
    live = _insert("Throwaway live question?")
    dead = _insert("Throwaway expired question?", ttl_seconds=-1)
    body = client.get("/api/v1/cache/entries", params={"source": "cache"}).json()
    flags = {e["id"]: e["expired"] for e in body["entries"]}
    assert flags == {live: False, dead: True}


def test_entries_rejects_invalid_source():
    assert client.get("/api/v1/cache/entries", params={"source": "bogus"}).status_code == 422


# --- GET /cache/stats -------------------------------------------------------------------

def test_stats_on_clean_cache():
    body = client.get("/api/v1/cache/stats").json()
    assert body == {
        "total_entries": FAQ_COUNT,
        "faq_entries": FAQ_COUNT,
        "generated_entries": 0,
        "expired_entries": 0,
        "similarity_threshold": settings.similarity_threshold,
        "cache_ttl_seconds": settings.cache_ttl_seconds,
    }


def test_stats_counts_generated_and_expired_entries():
    _insert("Throwaway live question?")
    _insert("Throwaway expired question?", ttl_seconds=-1)
    body = client.get("/api/v1/cache/stats").json()
    assert body["total_entries"] == FAQ_COUNT + 2
    assert body["faq_entries"] == FAQ_COUNT
    assert body["generated_entries"] == 2
    assert body["expired_entries"] == 1


# --- TTL semantics: expired entries are never served ------------------------------------

def test_live_generated_entry_is_served_as_a_hit():
    """Positive control for the expiry test below: without it, 'expired entry
    is not a hit' could pass simply because generated entries never hit."""
    question = "Do you offer gift wrapping for birthday presents?"
    eid = _insert(question, answer="Gift wrapping is not offered.")
    decision = cache_service.lookup(question).decision
    assert decision.is_hit and decision.match.id == eid


def test_expired_generated_entry_is_never_served_as_a_hit():
    question = "Do you offer gift wrapping for birthday presents?"
    eid = _insert(question, answer="Gift wrapping is not offered.", ttl_seconds=-1)
    decision = cache_service.lookup(question).decision
    assert not (decision.is_hit and decision.match.id == eid)


# --- End to end: miss -> write-back -> next ask hits -> delete -> miss again ---------------

def test_chat_write_back_then_hit_then_delete_then_miss_again(monkeypatch):
    question = "Do you offer gift wrapping for birthday presents?"
    answer = ("Gift wrapping is not available for orders placed through the "
              "app, but items are packed securely for delivery.")
    assert check_eligibility(question, answer, used_near_miss_context=False,
                             error=None).eligible

    monkeypatch.setattr(settings, "cache_store_generated", True)
    llm_calls = []

    def fake_generate(*args, **kwargs):
        llm_calls.append(args)
        return LLMAnswer(answer=answer, used_near_miss_context=False,
                         near_miss_id=None, error=None, latency_ms=100.0,
                         prompt_tokens=10, completion_tokens=10)

    monkeypatch.setattr(llm_service, "generate_answer", fake_generate)

    # 1. First ask: real lookup misses, stub LLM answers, answer is stored.
    first = client.post("/api/v1/chat", json={"query": question}).json()
    assert first["cache_hit"] is False and first["answer"] == answer
    stored_id = first["stored_entry_id"]
    assert stored_id is not None and first["not_stored_reason"] is None
    assert len(llm_calls) == 1

    # 2. The new entry is visible through the management API.
    listed = client.get("/api/v1/cache/entries", params={"source": "cache"}).json()
    assert [(e["id"], e["question"]) for e in listed["entries"]] == [(stored_id, question)]

    # 3. Same question again: a real cache hit, LLM NOT called again.
    second = client.post("/api/v1/chat", json={"query": question}).json()
    assert second["cache_hit"] is True and second["matched_id"] == stored_id
    assert second["answer"] == answer and second["llm_latency_ms"] is None
    assert len(llm_calls) == 1

    # 4. Delete it; the next ask is a miss again and calls the LLM again.
    assert client.delete(f"/api/v1/cache/entries/{stored_id}").status_code == 200
    third = client.post("/api/v1/chat", json={"query": question}).json()
    assert third["cache_hit"] is False
    assert len(llm_calls) == 2
