"""Day 3 Task 2: the evaluation benchmark engine.

Runs the labelled evaluation query set through retrieval once per query
(FAQ-only, via vector_search_service.search_timed(source="faq")), then
applies all five candidate thresholds to that SAME retrieved candidate list
via cache_service.decide_hit() - see PROJECT_PLAN.md's Day 3 decision log:
"retrieval is threshold-independent". This means:
  - Lookup latency (embed + query time) is measured ONCE per query per
    repetition and reported as a single top-level LatencyStats, not
    fabricated per threshold.
  - TP/FP/FN/TN, precision, recall, hit rate and the FP/FN example lists
    ARE per-threshold (classify_threshold() below).

No Gemini calls. No writes to the cache (nothing here ever calls
cache_service.insert()). Evaluation searches source="faq" only, so even if
runtime cache entries exist in the same collection, they can never be
retrieved or counted.

classify_threshold() is a pure function (no I/O) so its confusion-matrix /
precision / recall math can be unit-tested directly, without a model or
ChromaDB - see tests/test_benchmark_classify.py. run_benchmark() is the
integration layer that does the real retrieval - see
tests/test_benchmark_run.py.
"""
from __future__ import annotations

import json
import math
import os
import platform
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import settings
from app.services.cache_service import HitDecision, decide_hit
from app.services.vector_search import vector_search_service

DEFAULT_THRESHOLDS: list[float] = [0.75, 0.80, 0.85, 0.90, 0.95]
DEFAULT_REPETITIONS = 3

_DATA_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "evaluation_queries.json"
)


def _load_eval_queries() -> list[dict]:
    """The frozen, user-approved 100-query evaluation set. Never touched by
    this module (it is only ever read).
    """
    with open(_DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def _percentile_nearest_rank(values: list[float], pct: float) -> float:
    """Nearest-rank percentile, same definition as
    app.database.request_log._percentile_nearest_rank (ceil(pct/100 * n)-th
    smallest value). Duplicated (a few lines) rather than imported, to avoid
    coupling this module to the request log's internals for a trivial pure
    calculation - see module docstring. Assumes a non-empty list (callers
    here only ever call it with real measured samples).
    """
    ordered = sorted(values)
    rank = math.ceil(pct / 100 * len(ordered))
    return ordered[max(rank, 1) - 1]


@dataclass
class EvalExample:
    """One FP or FN example, carrying enough detail for the human review
    gate (Day 3 Step 3) to judge whether the cause is the threshold, the
    dataset labels, retrieval, or safety logic - per CLAUDE.md's evaluation
    expectations.
    """

    query_id: str
    query_text: str
    expected_faq_id: str | None
    category: str
    language: str
    matched_id: str | None
    similarity: float | None
    reason: str
    """One of: "no_match" (positive query, nothing passed threshold),
    "wrong_faq" (positive query, hit but the WRONG FAQ), "unexpected_hit"
    (negative query wrongly served as a hit)."""


@dataclass
class ThresholdResult:
    """Per-threshold outcome. Correctness definition (user-approved, Day 3
    decision log): a hit counts as correct only if the matched FAQ id
    equals expected_faq_id.
    """

    threshold: float
    true_positives: int
    false_positives: int
    false_negatives: int
    """Includes BOTH pure misses (nothing passed threshold) AND wrong_match_hits
    (see below) - a wrong-FAQ hit still counts as a missed positive for recall."""
    true_negatives: int
    wrong_match_hits: int
    """Subset already counted inside false_negatives above. Tracked
    separately because, unlike a pure miss, a wrong-FAQ hit ALSO inflates
    the "served as a hit" denominator and so also hurts precision."""
    precision: float | None
    """true_positives / (true_positives + false_positives + wrong_match_hits).
    None when nothing was ever served as a hit (undefined, not zero)."""
    recall: float | None
    """true_positives / total_positives. None when there are no positive
    queries at all."""
    hit_rate: float
    """Fraction of ALL queries (positive and negative) served as some
    hit - an operational number, not a quality metric."""
    false_positive_examples: list[EvalExample] = field(default_factory=list)
    false_negative_examples: list[EvalExample] = field(default_factory=list)


def classify_threshold(
    queries: list[dict], decisions: dict[str, HitDecision], threshold: float
) -> ThresholdResult:
    """Pure aggregation: bucket each query's already-computed HitDecision
    (see decide_hit()) into the confusion matrix for this one threshold,
    and build the FP/FN example lists for human review.

    queries: eval-query dicts with query_id, query_text, expected_faq_id,
    expected_match ("positive"/"negative"), category, language.
    decisions: one HitDecision per query_id, already computed against a
    shared retrieved candidate list (see run_benchmark()) - this function
    does no retrieval and makes no I/O calls.
    """
    if not queries:
        raise ValueError("queries must not be empty")

    tp = fp = fn_pure = tn = wrong_match = 0
    fp_examples: list[EvalExample] = []
    fn_examples: list[EvalExample] = []

    for q in queries:
        decision = decisions[q["query_id"]]
        matched_id = decision.match.id if decision.match else None
        similarity = decision.match.similarity if decision.match else None

        if q["expected_match"] == "positive":
            if decision.is_hit and matched_id == q["expected_faq_id"]:
                tp += 1
            elif decision.is_hit:
                wrong_match += 1
                fn_examples.append(_example(q, matched_id, similarity, "wrong_faq"))
            else:
                fn_pure += 1
                fn_examples.append(_example(q, matched_id, similarity, "no_match"))
        else:  # negative
            if decision.is_hit:
                fp += 1
                fp_examples.append(
                    _example(q, matched_id, similarity, "unexpected_hit")
                )
            else:
                tn += 1

    total_positives = tp + wrong_match + fn_pure
    all_hits = tp + fp + wrong_match

    return ThresholdResult(
        threshold=threshold,
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn_pure + wrong_match,
        true_negatives=tn,
        wrong_match_hits=wrong_match,
        precision=(tp / all_hits) if all_hits else None,
        recall=(tp / total_positives) if total_positives else None,
        hit_rate=all_hits / len(queries),
        false_positive_examples=fp_examples,
        false_negative_examples=fn_examples,
    )


def _example(
    q: dict, matched_id: str | None, similarity: float | None, reason: str
) -> EvalExample:
    return EvalExample(
        query_id=q["query_id"],
        query_text=q["query_text"],
        expected_faq_id=q["expected_faq_id"],
        category=q["category"],
        language=q["language"],
        matched_id=matched_id,
        similarity=similarity,
        reason=reason,
    )


@dataclass
class LatencyStats:
    """Lookup latency, measured once (threshold-independent - see module
    docstring), across repetitions * len(queries) real samples, excluding
    the discarded warm-up pass.
    """

    avg_embed_ms: float
    p95_embed_ms: float
    avg_query_ms: float
    p95_query_ms: float
    avg_total_ms: float
    """avg of (embed_ms + query_ms) per sample, i.e. the real lookup time a
    user would see - not a sum of the two separately-rounded averages."""
    p95_total_ms: float
    samples: int
    """repetitions * len(queries) - how many individual timed lookups the
    stats above are computed from."""


@dataclass
class RunConditions:
    """Everything CLAUDE.md's benchmarking rules ask to be documented
    alongside any reported number: model, dataset size, repetitions,
    hardware."""

    embedding_model: str
    dataset_size: int
    total_positives: int
    total_negatives: int
    thresholds: list[float]
    repetitions: int
    top_k: int
    platform: str
    processor: str
    cpu_count: int | None


@dataclass
class BenchmarkResult:
    run_conditions: RunConditions
    latency: LatencyStats
    thresholds: dict[float, ThresholdResult]


def run_benchmark(
    thresholds: list[float] | None = None,
    repetitions: int = DEFAULT_REPETITIONS,
    top_k: int = 3,
    queries: list[dict] | None = None,
) -> BenchmarkResult:
    """Run the evaluation set through retrieval once (FAQ-only), then apply
    every threshold in `thresholds` to that one retrieved candidate list per
    query (see module docstring - "retrieval is threshold-independent").

    queries: defaults to the real, frozen 100-query evaluation_queries.json;
    callers (mainly tests) may inject a smaller list instead. No Gemini
    call, no cache_service.insert() call anywhere in this function.
    """
    thresholds = list(DEFAULT_THRESHOLDS if thresholds is None else thresholds)
    queries = _load_eval_queries() if queries is None else queries
    if not queries:
        raise ValueError("queries must not be empty")

    # Warm-up pass, discarded - CLAUDE.md: "load the embedding model before
    # timing requests." Also opens the ChromaDB collection if not already open.
    vector_search_service.search_timed(
        queries[0]["query_text"], top_k=top_k, source="faq"
    )

    embed_samples: list[float] = []
    query_samples: list[float] = []
    first_pass_candidates: dict[str, list] = {}

    for rep in range(repetitions):
        for q in queries:
            timed = vector_search_service.search_timed(
                q["query_text"], top_k=top_k, source="faq"
            )
            embed_samples.append(timed.embed_ms)
            query_samples.append(timed.query_ms)
            if rep == 0:
                # Classification is deterministic for a fixed, unchanged
                # index (see HANDOFF.md's Chroma HNSW notes), so only the
                # first pass's candidates are needed for decide_hit() below;
                # later repetitions exist purely to get more latency samples.
                first_pass_candidates[q["query_id"]] = timed.results

    total_samples = [e + q for e, q in zip(embed_samples, query_samples)]
    latency = LatencyStats(
        avg_embed_ms=statistics.mean(embed_samples),
        p95_embed_ms=_percentile_nearest_rank(embed_samples, 95),
        avg_query_ms=statistics.mean(query_samples),
        p95_query_ms=_percentile_nearest_rank(query_samples, 95),
        avg_total_ms=statistics.mean(total_samples),
        p95_total_ms=_percentile_nearest_rank(total_samples, 95),
        samples=len(embed_samples),
    )

    threshold_results: dict[float, ThresholdResult] = {}
    for threshold in thresholds:
        decisions = {
            q["query_id"]: decide_hit(
                q["query_text"],
                first_pass_candidates[q["query_id"]],
                threshold,
                settings.min_top_margin,
            )
            for q in queries
        }
        threshold_results[threshold] = classify_threshold(queries, decisions, threshold)

    run_conditions = RunConditions(
        embedding_model=settings.embedding_model_name,
        dataset_size=len(queries),
        total_positives=sum(1 for q in queries if q["expected_match"] == "positive"),
        total_negatives=sum(1 for q in queries if q["expected_match"] == "negative"),
        thresholds=thresholds,
        repetitions=repetitions,
        top_k=top_k,
        platform=platform.platform(),
        processor=platform.processor() or platform.machine(),
        cpu_count=os.cpu_count(),
    )

    return BenchmarkResult(
        run_conditions=run_conditions, latency=latency, thresholds=threshold_results
    )
