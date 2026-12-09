"""Day 3 Task 2: persistence for benchmark runs - eval_run / eval_result
(see app/database/connection.py's schema). Never writes to request_log:
the Day 3 decision log reserves that table for the 'chat' origin (and, if a
live-LLM benchmark is ever added, origin='benchmark') - evaluation runs get
their own tables entirely.

Both inserts for one run happen inside a single get_connection() `with`
block, so they share one transaction: either the whole run (its eval_run
row plus every per-threshold eval_result row) is saved, or - on any error -
none of it is, via get_connection()'s rollback-on-exception behaviour.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict

from app.database.connection import get_connection
from evaluation.benchmark import BenchmarkResult

_RUN_INSERT_SQL = """
INSERT INTO eval_run (
    created_at, embedding_model, dataset_size, total_positives,
    total_negatives, repetitions, top_k, platform, processor, cpu_count,
    avg_embed_ms, p95_embed_ms, avg_query_ms, p95_query_ms, avg_total_ms,
    p95_total_ms, latency_samples
) VALUES (
    :created_at, :embedding_model, :dataset_size, :total_positives,
    :total_negatives, :repetitions, :top_k, :platform, :processor, :cpu_count,
    :avg_embed_ms, :p95_embed_ms, :avg_query_ms, :p95_query_ms, :avg_total_ms,
    :p95_total_ms, :latency_samples
)
"""

_RESULT_INSERT_SQL = """
INSERT INTO eval_result (
    run_id, threshold, true_positives, false_positives, false_negatives,
    true_negatives, wrong_match_hits, precision, recall, hit_rate,
    false_positive_examples_json, false_negative_examples_json
) VALUES (
    :run_id, :threshold, :true_positives, :false_positives, :false_negatives,
    :true_negatives, :wrong_match_hits, :precision, :recall, :hit_rate,
    :fp_json, :fn_json
)
"""


def save_benchmark_result(result: BenchmarkResult) -> int:
    """Insert one eval_run row and one eval_result row per threshold.
    Returns the new eval_run id. Raises on failure - unlike request_log's
    log_request(), this is the primary deliverable of an evaluation run,
    not a secondary log, so the caller (app/api/routes/evaluate.py)
    decides how to degrade, rather than this function swallowing errors.
    """
    rc = result.run_conditions
    lat = result.latency
    with get_connection() as conn:
        cursor = conn.execute(
            _RUN_INSERT_SQL,
            {
                "created_at": time.time(),
                "embedding_model": rc.embedding_model,
                "dataset_size": rc.dataset_size,
                "total_positives": rc.total_positives,
                "total_negatives": rc.total_negatives,
                "repetitions": rc.repetitions,
                "top_k": rc.top_k,
                "platform": rc.platform,
                "processor": rc.processor,
                "cpu_count": rc.cpu_count,
                "avg_embed_ms": lat.avg_embed_ms,
                "p95_embed_ms": lat.p95_embed_ms,
                "avg_query_ms": lat.avg_query_ms,
                "p95_query_ms": lat.p95_query_ms,
                "avg_total_ms": lat.avg_total_ms,
                "p95_total_ms": lat.p95_total_ms,
                "latency_samples": lat.samples,
            },
        )
        run_id = cursor.lastrowid

        for threshold, tr in result.thresholds.items():
            conn.execute(
                _RESULT_INSERT_SQL,
                {
                    "run_id": run_id,
                    "threshold": threshold,
                    "true_positives": tr.true_positives,
                    "false_positives": tr.false_positives,
                    "false_negatives": tr.false_negatives,
                    "true_negatives": tr.true_negatives,
                    "wrong_match_hits": tr.wrong_match_hits,
                    "precision": tr.precision,
                    "recall": tr.recall,
                    "hit_rate": tr.hit_rate,
                    "fp_json": json.dumps(
                        [asdict(e) for e in tr.false_positive_examples]
                    ),
                    "fn_json": json.dumps(
                        [asdict(e) for e in tr.false_negative_examples]
                    ),
                },
            )
    return run_id
