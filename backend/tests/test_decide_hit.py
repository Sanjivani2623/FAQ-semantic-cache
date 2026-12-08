"""Day 3 Task 1c: decide_hit() - a pure function that applies the
similarity threshold + negation guard to an already-retrieved candidate
list. No embedding model or ChromaDB needed: candidates are hand-built
SearchResult objects, so these tests are fast and deterministic (same
style as test_negation_guard.py).

Purity is the point: Day 3's benchmark (Task 2) needs to apply all five
candidate thresholds to ONE retrieved candidate list per query instead of
re-querying ChromaDB five times (PROJECT_PLAN.md's Day 3 decision log:
"retrieval is threshold-independent"). decide_hit() must not touch
vector_search_service, settings, or the clock - only its three arguments.
"""
from __future__ import annotations

from app.services.cache_service import HitDecision, decide_hit
from app.services.vector_search import SearchResult

AFFIRMS_CANCEL = SearchResult(
    id="FAQ-006",
    similarity=0.93,
    document="Can I cancel my order after placing it?",
    metadata={"source": "faq"},
)
UNRELATED = SearchResult(
    id="FAQ-001",
    similarity=0.50,
    document="How can I track my order?",
    metadata={"source": "faq"},
)


def test_empty_candidates_is_a_clean_miss():
    decision = decide_hit("Can I cancel my order?", [], threshold=0.87)
    assert decision == HitDecision(is_hit=False, match=None, negation_blocked=False)


def test_top_candidate_above_threshold_is_a_hit():
    decision = decide_hit("Can I cancel my order?", [AFFIRMS_CANCEL], threshold=0.87)
    assert decision.is_hit
    assert decision.match is AFFIRMS_CANCEL
    assert not decision.negation_blocked


def test_top_candidate_below_threshold_is_a_miss():
    decision = decide_hit("Can I cancel my order?", [AFFIRMS_CANCEL], threshold=0.95)
    assert not decision.is_hit
    assert decision.match is None
    assert not decision.negation_blocked


def test_threshold_boundary_is_inclusive():
    decision = decide_hit("Can I cancel my order?", [AFFIRMS_CANCEL], threshold=0.93)
    assert decision.is_hit
    assert decision.match is AFFIRMS_CANCEL


def test_negated_query_vetoes_a_passing_top_candidate():
    decision = decide_hit("I cannot cancel my order.", [AFFIRMS_CANCEL], threshold=0.87)
    assert not decision.is_hit
    assert decision.match is None
    assert decision.negation_blocked


def test_negation_guard_only_runs_when_threshold_already_passed():
    # Below threshold: must report a plain miss, not a negation-blocked one -
    # the guard should never even be consulted.
    decision = decide_hit("I cannot cancel my order.", [AFFIRMS_CANCEL], threshold=0.95)
    assert not decision.is_hit
    assert not decision.negation_blocked


def test_only_the_top_ranked_candidate_is_considered():
    # AFFIRMS_CANCEL (0.93) outranks UNRELATED (0.50); ranking is the
    # caller's job (already done by retrieval), decide_hit just trusts it.
    decision = decide_hit("Can I cancel my order?", [AFFIRMS_CANCEL, UNRELATED], threshold=0.87)
    assert decision.is_hit
    assert decision.match is AFFIRMS_CANCEL


def test_is_a_pure_function_same_inputs_same_output():
    candidates = [AFFIRMS_CANCEL]
    first = decide_hit("Can I cancel my order?", candidates, threshold=0.87)
    second = decide_hit("Can I cancel my order?", candidates, threshold=0.87)
    assert first == second
    # Must not mutate its inputs either.
    assert candidates == [AFFIRMS_CANCEL]
