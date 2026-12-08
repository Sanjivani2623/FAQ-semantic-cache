"""Task 8a: POST /api/v1/chat - response contract and behaviour.

test_chat_request_logging.py covers what /chat writes to the SQLite log;
this file covers what the API returns and which side effects it triggers
(LLM call, cache write-back) on each path. cache_service.lookup, the Gemini
call, and cache_service.insert are all stubbed: no ChromaDB access, no
network, no cost. Retrieval quality itself is covered by
test_cache_service_core.py against the real index.
"""
import pytest
from fastapi.testclient import TestClient

from app.api.routes.chat import _LLM_ERROR_FALLBACK
from app.core.config import settings
from app.main import app
from app.services import cache_service
from app.services.cache_eligibility import check_eligibility
from app.services.cache_service import CacheLookupResult, ThresholdDecision
from app.services.llm_service import LLMAnswer, llm_service
from app.services.vector_search import SearchResult

URL = "/api/v1/chat"
client = TestClient(app)  # no `with`: startup (model warmup) not needed

# Generic, long enough, no PII/specifics: passes check_eligibility (asserted
# per-test below, so a rules change fails loudly here instead of silently
# invalidating the test).
GOOD_ANSWER = (
    "You can usually return eligible items within the return window shown on "
    "your order page, and the refund goes back to your original payment method."
)
GOOD_QUERY = "Can I return an item after the return window?"

CHAT_RESPONSE_FIELDS = {
    "query", "cache_hit", "answer", "similarity", "matched_id", "category",
    "used_near_miss_context", "near_miss_id", "error", "stored_entry_id",
    "not_stored_reason", "lookup_latency_ms", "llm_latency_ms",
    "total_latency_ms",
}


class Recorder:
    """Captures calls to the stubbed lookup / LLM / insert."""

    def __init__(self):
        self.lookup_calls = []
        self.llm_calls = []
        self.insert_calls = []


@pytest.fixture
def rec(monkeypatch):
    r = Recorder()
    monkeypatch.setattr(settings, "cache_store_generated", True)

    def fake_insert(**kwargs):
        r.insert_calls.append(kwargs)
        return "CACHE-test123"

    monkeypatch.setattr(cache_service, "insert", fake_insert)
    return r


def _candidate(sim=0.95, cid="FAQ-001", source="faq"):
    return SearchResult(
        id=cid, similarity=sim, document="How can I track my order?",
        metadata={"answer": "Use the Orders tab.", "category": "order_tracking",
                  "source": source},
    )


def _stub_lookup(monkeypatch, rec, *, hit, candidates, ms=12.0):
    match = candidates[0] if (hit and candidates) else None
    decision = ThresholdDecision(
        query_text="q", threshold=0.87, candidates=candidates,
        is_hit=hit, match=match, negation_blocked=False,
    )

    def fake_lookup(query, **kwargs):
        rec.lookup_calls.append(query)
        return CacheLookupResult(decision, ms)

    monkeypatch.setattr(cache_service, "lookup", fake_lookup)


def _stub_llm(monkeypatch, rec, **overrides):
    fields = dict(
        answer=GOOD_ANSWER, used_near_miss_context=False, near_miss_id=None,
        error=None, latency_ms=300.0, prompt_tokens=40, completion_tokens=20,
    )
    fields.update(overrides)

    def fake_generate(*args, **kwargs):
        rec.llm_calls.append(args)
        return LLMAnswer(**fields)

    monkeypatch.setattr(llm_service, "generate_answer", fake_generate)


# --- Hit path --------------------------------------------------------------

def test_hit_response_contract(monkeypatch, rec):
    _stub_lookup(monkeypatch, rec, hit=True, candidates=[_candidate()], ms=12.0)
    resp = client.post(URL, json={"query": "where can I see my parcel"})
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == CHAT_RESPONSE_FIELDS
    assert body["query"] == "where can I see my parcel"
    assert body["cache_hit"] is True
    assert body["answer"] == "Use the Orders tab."
    assert body["similarity"] == pytest.approx(0.95)
    assert body["matched_id"] == "FAQ-001"
    assert body["category"] == "order_tracking"
    # Miss-only fields are empty/default on a hit.
    assert body["used_near_miss_context"] is False
    assert body["near_miss_id"] is None and body["error"] is None
    assert body["stored_entry_id"] is None and body["not_stored_reason"] is None
    assert body["llm_latency_ms"] is None
    assert body["lookup_latency_ms"] == pytest.approx(12.0)
    assert body["total_latency_ms"] == pytest.approx(12.0)


def test_hit_never_calls_llm_or_writes_back(monkeypatch, rec):
    """Plan requirement: Gemini is called only on cache misses."""
    _stub_lookup(monkeypatch, rec, hit=True, candidates=[_candidate()])
    _stub_llm(monkeypatch, rec)
    client.post(URL, json={"query": GOOD_QUERY})
    assert rec.llm_calls == []
    assert rec.insert_calls == []


def test_hit_on_generated_entry_returns_its_stored_answer(monkeypatch, rec):
    cand = _candidate(cid="CACHE-abc", source="cache")
    cand.metadata["answer"] = "A previously generated answer."
    cand.metadata["category"] = "generated"
    _stub_lookup(monkeypatch, rec, hit=True, candidates=[cand])
    body = client.post(URL, json={"query": GOOD_QUERY}).json()
    assert body["cache_hit"] is True and body["matched_id"] == "CACHE-abc"
    assert body["answer"] == "A previously generated answer."
    assert body["category"] == "generated"


def test_unicode_query_is_echoed_exactly(monkeypatch, rec):
    query = "\u092e\u0947\u0930\u093e \u0911\u0930\u094d\u0921\u0930 \u0915\u0939\u093e\u0901 \u0939\u0948?"
    _stub_lookup(monkeypatch, rec, hit=True, candidates=[_candidate()])
    body = client.post(URL, json={"query": query}).json()
    assert body["query"] == query
    assert rec.lookup_calls == [query]


# --- Miss path -------------------------------------------------------------

def test_miss_response_contract_with_llm_answer(monkeypatch, rec):
    assert check_eligibility(GOOD_QUERY, GOOD_ANSWER, used_near_miss_context=False,
                             error=None).eligible
    _stub_lookup(monkeypatch, rec, hit=False, candidates=[_candidate(sim=0.7)], ms=12.0)
    _stub_llm(monkeypatch, rec, latency_ms=300.0)
    resp = client.post(URL, json={"query": GOOD_QUERY})
    assert resp.status_code == 200
    body = resp.json()
    assert set(body) == CHAT_RESPONSE_FIELDS
    assert body["cache_hit"] is False
    assert body["answer"] == GOOD_ANSWER
    # No single matched entry on a miss.
    assert body["similarity"] is None and body["matched_id"] is None
    assert body["category"] is None
    assert body["error"] is None
    assert body["llm_latency_ms"] == pytest.approx(300.0)
    assert body["lookup_latency_ms"] == pytest.approx(12.0)
    assert body["total_latency_ms"] >= 312.0  # lookup + llm (+ write-back time)
    assert len(rec.llm_calls) == 1


def test_miss_passes_query_candidates_and_threshold_to_llm(monkeypatch, rec):
    cands = [_candidate(sim=0.8)]
    _stub_lookup(monkeypatch, rec, hit=False, candidates=cands)
    _stub_llm(monkeypatch, rec)
    client.post(URL, json={"query": GOOD_QUERY})
    query, candidates, threshold = rec.llm_calls[0]
    assert query == GOOD_QUERY
    assert candidates == cands
    assert threshold == pytest.approx(0.87)


def test_llm_error_returns_200_with_fallback_answer(monkeypatch, rec):
    _stub_lookup(monkeypatch, rec, hit=False, candidates=[])
    _stub_llm(monkeypatch, rec, answer=None, error="TimeoutError: boom",
              prompt_tokens=None, completion_tokens=None)
    resp = client.post(URL, json={"query": GOOD_QUERY})
    assert resp.status_code == 200
    body = resp.json()
    assert body["cache_hit"] is False
    assert body["answer"] == _LLM_ERROR_FALLBACK   # safe user-facing text
    assert body["error"] == "TimeoutError: boom"   # for debugging, not display
    # The fallback message must never be cached as if it were a real answer.
    assert body["stored_entry_id"] is None
    assert body["not_stored_reason"] == "llm_error"
    assert rec.insert_calls == []


def test_near_miss_context_is_reported_and_not_stored(monkeypatch, rec):
    expected_reason = check_eligibility(
        GOOD_QUERY, GOOD_ANSWER, used_near_miss_context=True, error=None
    ).reason
    assert expected_reason is not None  # near-miss-assisted answers are ineligible
    _stub_lookup(monkeypatch, rec, hit=False, candidates=[_candidate(sim=0.84)])
    _stub_llm(monkeypatch, rec, used_near_miss_context=True, near_miss_id="FAQ-001")
    body = client.post(URL, json={"query": GOOD_QUERY}).json()
    assert body["used_near_miss_context"] is True
    assert body["near_miss_id"] == "FAQ-001"
    assert body["answer"] == GOOD_ANSWER
    assert body["stored_entry_id"] is None
    assert body["not_stored_reason"] == expected_reason
    assert rec.insert_calls == []


# --- Write-back (Task 5) ---------------------------------------------------

def test_eligible_answer_is_stored_and_id_returned(monkeypatch, rec):
    query = f"  {GOOD_QUERY}  "  # surrounding whitespace must be stripped on store
    assert check_eligibility(query, GOOD_ANSWER, used_near_miss_context=False,
                             error=None).eligible
    _stub_lookup(monkeypatch, rec, hit=False, candidates=[_candidate(sim=0.6)])
    _stub_llm(monkeypatch, rec, answer=f"  {GOOD_ANSWER}  ")
    body = client.post(URL, json={"query": query}).json()
    assert body["stored_entry_id"] == "CACHE-test123"
    assert body["not_stored_reason"] is None
    assert len(rec.insert_calls) == 1
    call = rec.insert_calls[0]
    assert call["question"] == GOOD_QUERY
    assert call["answer"] == GOOD_ANSWER
    assert call["category"] == "generated"
    assert call["language"] == "en"


def test_store_disabled_skips_write_back(monkeypatch, rec):
    monkeypatch.setattr(settings, "cache_store_generated", False)
    _stub_lookup(monkeypatch, rec, hit=False, candidates=[])
    _stub_llm(monkeypatch, rec)
    body = client.post(URL, json={"query": GOOD_QUERY}).json()
    assert body["answer"] == GOOD_ANSWER           # user still gets the answer
    assert body["stored_entry_id"] is None
    assert body["not_stored_reason"] == "store_disabled"
    assert rec.insert_calls == []


def test_query_with_specifics_is_not_stored(monkeypatch, rec):
    query = "my order OD1234567 is late, where is it?"
    expected_reason = check_eligibility(
        query, GOOD_ANSWER, used_near_miss_context=False, error=None
    ).reason
    assert expected_reason is not None  # default-deny on order specifics / digits
    _stub_lookup(monkeypatch, rec, hit=False, candidates=[])
    _stub_llm(monkeypatch, rec)
    body = client.post(URL, json={"query": query}).json()
    assert body["answer"] == GOOD_ANSWER
    assert body["stored_entry_id"] is None
    assert body["not_stored_reason"] == expected_reason
    assert rec.insert_calls == []


def test_insert_failure_never_breaks_the_response(monkeypatch, rec):
    def boom(**kwargs):
        raise RuntimeError("chroma exploded")

    monkeypatch.setattr(cache_service, "insert", boom)
    _stub_lookup(monkeypatch, rec, hit=False, candidates=[])
    _stub_llm(monkeypatch, rec)
    resp = client.post(URL, json={"query": GOOD_QUERY})
    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == GOOD_ANSWER
    assert body["stored_entry_id"] is None
    assert body["not_stored_reason"] == "insert_failed"


# --- Request validation ----------------------------------------------------

@pytest.mark.parametrize("payload", [
    {},                        # missing field
    {"query": ""},             # empty string (min_length=1)
    {"query": None},
    {"query": 123},            # wrong type: pydantic v2 does not coerce int->str
    {"query": "   "},          # blank: spaces only
    {"query": "\n\t  \r\n"},   # blank: other whitespace
    {"query": "x" * 501},      # over the 500-char maximum
    {"question": "wrong key"},
])
def test_invalid_payloads_are_rejected_before_any_work(monkeypatch, rec, payload):
    _stub_lookup(monkeypatch, rec, hit=True, candidates=[_candidate()])
    _stub_llm(monkeypatch, rec)
    resp = client.post(URL, json=payload)
    assert resp.status_code == 422
    assert rec.lookup_calls == [] and rec.llm_calls == []


def test_missing_body_is_422(monkeypatch, rec):
    _stub_lookup(monkeypatch, rec, hit=True, candidates=[_candidate()])
    assert client.post(URL).status_code == 422
    assert rec.lookup_calls == []


def test_chat_rejects_get(monkeypatch, rec):
    assert client.get(URL).status_code == 405


@pytest.mark.parametrize("query", [
    "x" * 500,                         # exactly at the maximum
    "a",                               # shortest non-blank query
    "  padded query with spaces  ",    # surrounding whitespace is fine
    "multi\nline\tquery",              # inner whitespace is fine
])
def test_valid_boundary_queries_are_accepted(monkeypatch, rec, query):
    _stub_lookup(monkeypatch, rec, hit=True, candidates=[_candidate()])
    resp = client.post(URL, json={"query": query})
    assert resp.status_code == 200
    assert resp.json()["query"] == query   # echoed unchanged, not mutated
    assert rec.lookup_calls == [query]


def test_validation_error_names_the_query_field(monkeypatch, rec):
    resp = client.post(URL, json={"query": "   "})
    assert resp.status_code == 422
    locs = [err["loc"] for err in resp.json()["detail"]]
    assert ["body", "query"] in [list(loc) for loc in locs]
