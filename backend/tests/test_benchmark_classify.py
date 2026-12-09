"""Day 3 Task 2: unit tests for classify_threshold() - the pure aggregation
step of the benchmark engine. No embedding model or ChromaDB needed:
HitDecision/SearchResult objects are hand-built, and decisions are supplied
directly, so these tests are fast and deterministic (same style as
test_decide_hit.py).

Correctness definition under test (Day 3 decision log, user-approved): a
hit counts as correct only if the matched FAQ id equals expected_faq_id. A
hit on a positive query with the WRONG FAQ counts as a miss for recall AND
inflates the "served as a hit" denominator for precision.
"""
from __future__ import annotations

import pytest

from app.services.cache_service import HitDecision
from app.services.vector_search import SearchResult
from evaluation.benchmark import classify_threshold

FAQ_001 = SearchResult(
    id="FAQ-001", similarity=0.95, document="How can I track my order?",
    metadata={"source": "faq"},
)

QUERIES = [
    {  # correct hit
        "query_id": "Q-1", "query_text": "track order",
        "expected_faq_id": "FAQ-001", "expected_match": "positive",
        "category": "order_tracking", "language": "en",
    },
    {  # positive query, but the retrieved hit is the WRONG FAQ
        "query_id": "Q-2", "query_text": "status meaning",
        "expected_faq_id": "FAQ-002", "expected_match": "positive",
        "category": "order_tracking", "language": "en",
    },
    {  # negative query, correctly missed
        "query_id": "Q-3", "query_text": "weather",
        "expected_faq_id": None, "expected_match": "negative",
        "category": "unrelated", "language": "en",
    },
    {  # negative query, wrongly served as a hit
        "query_id": "Q-4", "query_text": "similar wording, different intent",
        "expected_faq_id": None, "expected_match": "negative",
        "category": "hard_negative", "language": "en",
    },
    {  # positive query, genuinely missed (no candidate passed threshold)
        "query_id": "Q-5", "query_text": "truly missed positive",
        "expected_faq_id": "FAQ-001", "expected_match": "positive",
        "category": "order_tracking", "language": "en",
    },
]

DECISIONS = {
    "Q-1": HitDecision(is_hit=True, match=FAQ_001, negation_blocked=False),
    "Q-2": HitDecision(is_hit=True, match=FAQ_001, negation_blocked=False),
    "Q-3": HitDecision(is_hit=False, match=None, negation_blocked=False),
    "Q-4": HitDecision(is_hit=True, match=FAQ_001, negation_blocked=False),
    "Q-5": HitDecision(is_hit=False, match=None, negation_blocked=False),
}


def test_confusion_matrix_counts():
    result = classify_threshold(QUERIES, DECISIONS, threshold=0.87)
    assert result.true_positives == 1       # Q-1
    assert result.wrong_match_hits == 1      # Q-2
    assert result.false_negatives == 2       # Q-2 (wrong match) + Q-5 (pure miss)
    assert result.false_positives == 1       # Q-4
    assert result.true_negatives == 1        # Q-3


def test_precision_recall_hit_rate_math():
    result = classify_threshold(QUERIES, DECISIONS, threshold=0.87)
    # all_hits = tp + fp + wrong_match = 1 + 1 + 1 = 3
    assert result.precision == pytest.approx(1 / 3)
    # total_positives = tp + wrong_match + fn(pure) = 1 + 1 + 1 = 3
    assert result.recall == pytest.approx(1 / 3)
    assert result.hit_rate == pytest.approx(3 / 5)
    assert result.threshold == 0.87


def test_false_positive_examples_list_only_negative_hits():
    result = classify_threshold(QUERIES, DECISIONS, threshold=0.87)
    assert [e.query_id for e in result.false_positive_examples] == ["Q-4"]
    example = result.false_positive_examples[0]
    assert example.matched_id == "FAQ-001"
    assert example.reason == "unexpected_hit"


def test_false_negative_examples_include_both_reasons():
    result = classify_threshold(QUERIES, DECISIONS, threshold=0.87)
    by_id = {e.query_id: e for e in result.false_negative_examples}
    assert set(by_id) == {"Q-2", "Q-5"}
    assert by_id["Q-2"].reason == "wrong_faq"
    assert by_id["Q-2"].matched_id == "FAQ-001"
    assert by_id["Q-5"].reason == "no_match"
    assert by_id["Q-5"].matched_id is None


def test_no_hits_at_all_gives_none_precision_not_zero():
    queries = [QUERIES[2]]  # just Q-3, a negative, correctly missed
    decisions = {"Q-3": DECISIONS["Q-3"]}
    result = classify_threshold(queries, decisions, threshold=0.95)
    assert result.precision is None
    assert result.recall is None  # no positive queries at all
    assert result.hit_rate == 0.0


def test_perfect_run_has_full_precision_and_recall():
    queries = [QUERIES[0], QUERIES[2]]  # Q-1 (correct hit) + Q-3 (correct miss)
    decisions = {"Q-1": DECISIONS["Q-1"], "Q-3": DECISIONS["Q-3"]}
    result = classify_threshold(queries, decisions, threshold=0.87)
    assert result.precision == 1.0
    assert result.recall == 1.0
    assert result.false_positives == 0
    assert result.false_negatives == 0


def test_empty_queries_raises():
    with pytest.raises(ValueError):
        classify_threshold([], {}, threshold=0.87)
