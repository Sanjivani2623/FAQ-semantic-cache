"""Day 3 Task 2: persistence tests for eval_run / eval_result.

Points settings.request_log_db_path at a pytest temp file (same DB file as
request_log - one SQLite file, multiple tables), so no test ever touches
the real backend/data/request_log.db. No embedding model, Chroma, or
Gemini involved: BenchmarkResult objects are hand-built, same style as
test_request_log.py.
"""
import json
import sqlite3

import pytest

from app.core.config import settings
from app.database import connection
from app.database.eval_log import save_benchmark_result
from evaluation.benchmark import (
    BenchmarkResult,
    EvalExample,
    LatencyStats,
    RunConditions,
    ThresholdResult,
)


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test_eval_log.db"
    monkeypatch.setattr(settings, "request_log_db_path", str(path))
    return path


def _fake_result(thresholds=(0.87,)):
    run_conditions = RunConditions(
        embedding_model="intfloat/multilingual-e5-small",
        dataset_size=3, total_positives=1, total_negatives=2,
        thresholds=list(thresholds), repetitions=1, top_k=3,
        platform="Windows-11", processor="Intel64", cpu_count=8,
    )
    latency = LatencyStats(
        avg_embed_ms=5.0, p95_embed_ms=7.0, avg_query_ms=2.0, p95_query_ms=3.0,
        avg_total_ms=7.0, p95_total_ms=10.0, samples=3,
    )
    fp_example = EvalExample(
        query_id="Q-4", query_text="similar wording", expected_faq_id=None,
        category="hard_negative", language="en", matched_id="FAQ-001",
        similarity=0.90, reason="unexpected_hit",
    )
    fn_example = EvalExample(
        query_id="Q-5", query_text="truly missed", expected_faq_id="FAQ-001",
        category="order_tracking", language="en", matched_id=None,
        similarity=None, reason="no_match",
    )
    threshold_results = {
        t: ThresholdResult(
            threshold=t, true_positives=1, false_positives=1,
            false_negatives=1, true_negatives=1, wrong_match_hits=0,
            precision=0.5, recall=0.5, hit_rate=2 / 3,
            false_positive_examples=[fp_example],
            false_negative_examples=[fn_example],
        )
        for t in thresholds
    }
    return BenchmarkResult(
        run_conditions=run_conditions, latency=latency, thresholds=threshold_results
    )


def test_schema_creates_new_tables(db_path):
    connection.init_db()
    conn = sqlite3.connect(db_path)
    try:
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        assert {"eval_run", "eval_result"} <= tables
    finally:
        conn.close()


def test_save_round_trip(db_path):
    result = _fake_result(thresholds=(0.80, 0.87))
    run_id = save_benchmark_result(result)
    assert run_id is not None

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        run_row = conn.execute(
            "SELECT * FROM eval_run WHERE id = ?", (run_id,)
        ).fetchone()
        assert run_row["embedding_model"] == "intfloat/multilingual-e5-small"
        assert run_row["dataset_size"] == 3
        assert run_row["repetitions"] == 1
        assert run_row["avg_embed_ms"] == pytest.approx(5.0)
        assert run_row["created_at"] > 0

        result_rows = conn.execute(
            "SELECT * FROM eval_result WHERE run_id = ? ORDER BY threshold",
            (run_id,),
        ).fetchall()
        assert [r["threshold"] for r in result_rows] == [0.80, 0.87]
        for r in result_rows:
            assert r["true_positives"] == 1
            assert r["precision"] == pytest.approx(0.5)
            fp_examples = json.loads(r["false_positive_examples_json"])
            assert fp_examples[0]["query_id"] == "Q-4"
            fn_examples = json.loads(r["false_negative_examples_json"])
            assert fn_examples[0]["query_id"] == "Q-5"
    finally:
        conn.close()


def test_multiple_runs_get_distinct_increasing_ids(db_path):
    id1 = save_benchmark_result(_fake_result())
    id2 = save_benchmark_result(_fake_result())
    assert id2 > id1


def test_never_writes_to_request_log(db_path):
    save_benchmark_result(_fake_result())
    conn = sqlite3.connect(db_path)
    try:
        count = conn.execute("SELECT COUNT(*) FROM request_log").fetchone()[0]
        assert count == 0
    finally:
        conn.close()


def test_precision_and_recall_round_trip_as_null_when_none(db_path):
    result = _fake_result()
    for tr in result.thresholds.values():
        tr.precision = None
        tr.recall = None
    run_id = save_benchmark_result(result)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(
            "SELECT * FROM eval_result WHERE run_id = ?", (run_id,)
        ).fetchone()
        assert row["precision"] is None
        assert row["recall"] is None
    finally:
        conn.close()
