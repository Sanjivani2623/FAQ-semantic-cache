"""Day 3 Task 2: integration smoke test for run_benchmark() - the real
embedding model + a throwaway ChromaDB index (never the real data/chroma_db;
see isolated_faq_index in conftest.py), with a tiny, hand-picked set of real
eval queries whose behaviour at threshold=0.87 is already confirmed stable
by test_cache_service_core.py.

This deliberately does NOT re-derive exact numbers for every threshold -
only threshold=0.87 is asserted precisely. The point of this test is to
verify the wiring (retrieval -> decide_hit -> classify_threshold -> latency
aggregation -> run_conditions), not to re-prove retrieval quality.
"""
from __future__ import annotations

import pytest

from evaluation.benchmark import run_benchmark

# Q-001 (positive, FAQ-001): confirmed correct hit at 0.87 in test_cache_service_core.py.
# Q-061 (negative, FAQ-006 "attached" but is a negated-cancel hard negative):
#   confirmed negation_blocked == correct miss at 0.87.
# Q-086 (negative, no expected FAQ): confirmed correct miss (unrelated).
TINY_QUERIES = [
    {
        "query_id": "Q-001", "query_text": "Where can I see my order's live location?",
        "expected_faq_id": "FAQ-001", "expected_match": "positive",
        "category": "order_tracking", "language": "en",
    },
    {
        "query_id": "Q-061", "query_text": "I cannot cancel my order.",
        "expected_faq_id": "FAQ-006", "expected_match": "negative",
        "category": "order_cancellation", "language": "en",
    },
    {
        "query_id": "Q-086", "query_text": "What's the weather like today?",
        "expected_faq_id": None, "expected_match": "negative",
        "category": "unrelated", "language": "en",
    },
]


@pytest.fixture(autouse=True)
def _use_isolated_index(isolated_faq_index):
    yield


def test_run_benchmark_known_stable_outcomes_at_default_threshold():
    result = run_benchmark(thresholds=[0.87], repetitions=1, queries=TINY_QUERIES)
    r = result.thresholds[0.87]
    assert r.true_positives == 1   # Q-001
    assert r.true_negatives == 2   # Q-061 (negation-blocked), Q-086 (unrelated)
    assert r.false_positives == 0
    assert r.false_negatives == 0
    assert r.precision == 1.0
    assert r.recall == 1.0


def test_run_benchmark_covers_every_requested_threshold():
    thresholds = [0.75, 0.87, 0.95]
    result = run_benchmark(thresholds=thresholds, repetitions=1, queries=TINY_QUERIES)
    assert set(result.thresholds.keys()) == set(thresholds)
    for t in thresholds:
        assert result.thresholds[t].threshold == t


def test_latency_is_real_measured_positive_floats():
    result = run_benchmark(thresholds=[0.87], repetitions=2, queries=TINY_QUERIES)
    lat = result.latency
    assert lat.avg_embed_ms > 0 and lat.p95_embed_ms > 0
    assert lat.avg_query_ms > 0 and lat.p95_query_ms > 0
    assert lat.avg_total_ms > 0 and lat.p95_total_ms > 0
    # 2 repetitions * 3 queries, warm-up pass excluded from the sample count.
    assert lat.samples == 6


def test_run_conditions_reflect_inputs():
    result = run_benchmark(
        thresholds=[0.80, 0.90], repetitions=2, top_k=3, queries=TINY_QUERIES
    )
    rc = result.run_conditions
    assert rc.dataset_size == 3
    assert rc.total_positives == 1
    assert rc.total_negatives == 2
    assert rc.thresholds == [0.80, 0.90]
    assert rc.repetitions == 2
    assert rc.top_k == 3
    assert rc.embedding_model  # non-empty, whatever settings currently says
    assert rc.platform and isinstance(rc.cpu_count, (int, type(None)))


def test_retrieval_is_faq_only():
    # Insert a runtime cache entry whose text would otherwise be the
    # unambiguous top-1 match for a query, and confirm the benchmark never
    # considers it (source="faq" filter, same rule as cache_service.evaluate
    # with source="faq").
    from app.services import cache_service

    cache_service.insert(
        question="Where can I see my order's live location?",
        answer="Test-only answer that must never be served by the benchmark.",
        category="generated", language="en",
    )
    result = run_benchmark(thresholds=[0.87], repetitions=1, queries=[TINY_QUERIES[0]])
    r = result.thresholds[0.87]
    assert r.true_positives == 1  # still resolves to the real FAQ-001, not the cache entry


def test_empty_queries_raises():
    with pytest.raises(ValueError):
        run_benchmark(queries=[])
