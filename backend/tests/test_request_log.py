"""Task 7a tests: request log schema, insert, and summary().

All tests point settings.request_log_db_path at a pytest temp file, so they
never touch the real backend/data/request_log.db. No embedding model, Chroma,
or Gemini involved.
"""
import sqlite3

import pytest

from app.core.config import settings
from app.database import connection, request_log
from app.database.request_log import RequestLogRecord, log_request, summary


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test_request_log.db"
    monkeypatch.setattr(settings, "request_log_db_path", str(path))
    return path


def _hit(total=10.0, **kw):
    return RequestLogRecord(
        cache_hit=True, threshold=0.87, lookup_latency_ms=total,
        total_latency_ms=total, top_candidate_id="FAQ-001",
        top_similarity=0.95, matched_id="FAQ-001", matched_source="faq", **kw,
    )


def _miss(total=500.0, llm=480.0, **kw):
    return RequestLogRecord(
        cache_hit=False, threshold=0.87, lookup_latency_ms=total - llm,
        total_latency_ms=total, llm_latency_ms=llm, **kw,
    )


def test_init_creates_schema_version_and_wal(db_path):
    connection.init_db()
    conn = sqlite3.connect(db_path)
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert "request_log" in tables
        assert conn.execute("PRAGMA user_version").fetchone()[0] == connection.SCHEMA_VERSION
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    finally:
        conn.close()


def test_init_is_idempotent(db_path):
    connection.init_db()
    log_request(_hit())
    connection.init_db()  # must not wipe or fail
    assert summary(origin=None)["total_requests"] == 1


def test_insert_round_trip_hit_and_miss(db_path):
    hit_id = log_request(_hit(query_text="how do i track my order"))
    miss_id = log_request(_miss(
        query_text="swallow speed?", used_near_miss_context=True,
        near_miss_id="FAQ-026", prompt_tokens=40, completion_tokens=25,
        not_stored_reason="near_miss_context",
    ))
    assert hit_id is not None and miss_id is not None

    rows = {r["id"]: r for r in request_log.recent()}
    h, m = rows[hit_id], rows[miss_id]
    assert h["cache_hit"] == 1 and h["matched_id"] == "FAQ-001"
    assert h["matched_source"] == "faq" and h["llm_latency_ms"] is None
    assert h["origin"] == "chat" and h["created_at"] > 0
    assert m["cache_hit"] == 0 and m["used_near_miss_context"] == 1
    assert m["near_miss_id"] == "FAQ-026" and m["prompt_tokens"] == 40
    assert m["not_stored_reason"] == "near_miss_context"


def test_none_query_text_is_stored_as_null(db_path):
    row_id = log_request(_hit(query_text=None))
    row = next(r for r in request_log.recent() if r["id"] == row_id)
    assert row["query_text"] is None


def test_query_text_truncated(db_path):
    row_id = log_request(_hit(query_text="x" * 2000))
    row = next(r for r in request_log.recent() if r["id"] == row_id)
    assert len(row["query_text"]) == request_log.MAX_QUERY_CHARS


def test_summary_empty(db_path):
    s = summary()
    assert s["total_requests"] == 0 and s["cache_hits"] == 0
    assert s["hit_rate"] is None and s["p95_total_latency_ms"] is None
    assert s["avg_total_latency_ms"] is None
    assert s["total_prompt_tokens"] is None and s["requests_with_token_data"] == 0


def test_summary_counts_and_averages(db_path):
    for _ in range(3):
        log_request(_hit(total=10.0))
    log_request(_miss(total=500.0, llm=480.0, prompt_tokens=40, completion_tokens=20))
    log_request(_miss(total=300.0, llm=280.0, llm_error="TimeoutError: x"))
    s = summary()
    assert s["total_requests"] == 5
    assert s["cache_hits"] == 3 and s["cache_misses"] == 2
    assert s["hit_rate"] == pytest.approx(0.6)
    assert s["llm_calls_made"] == 2  # errored call still counts as made
    assert s["llm_calls_avoided"] == 3
    assert s["avg_hit_latency_ms"] == pytest.approx(10.0)
    assert s["avg_miss_latency_ms"] == pytest.approx(400.0)
    assert s["avg_total_latency_ms"] == pytest.approx((30 + 500 + 300) / 5)
    # Tokens: only the one row that has provider data contributes.
    assert s["total_prompt_tokens"] == 40 and s["total_completion_tokens"] == 20
    assert s["requests_with_token_data"] == 1


def test_p95_nearest_rank_is_exact_on_known_values():
    p = request_log._percentile_nearest_rank
    assert p([float(i) for i in range(1, 21)], 95) == 19.0    # ceil(.95*20)=19
    assert p([float(i) for i in range(1, 101)], 95) == 95.0   # ceil(.95*100)=95
    assert p([7.0], 95) == 7.0
    assert p([], 95) is None


def test_summary_p95_from_rows(db_path):
    for i in range(1, 21):
        log_request(_hit(total=float(i)))
    assert summary()["p95_total_latency_ms"] == 19.0


def test_summary_origin_filter(db_path):
    log_request(_hit())
    log_request(_hit(origin="eval"))
    log_request(_hit(origin="eval"))
    assert summary()["total_requests"] == 1                  # default: chat only
    assert summary(origin="eval")["total_requests"] == 2
    assert summary(origin=None)["total_requests"] == 3


def test_summary_since_filter(db_path):
    log_request(_hit(created_at=1000.0))
    log_request(_hit(created_at=2000.0))
    assert summary(since=1500.0)["total_requests"] == 1


def test_log_request_never_raises_on_failure(tmp_path, monkeypatch):
    # Make the DB's parent "directory" a regular file, so init must fail.
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("x")
    monkeypatch.setattr(settings, "request_log_db_path", str(blocker / "x.db"))
    assert log_request(_hit()) is None  # swallowed, logged, not raised


def test_recovers_if_db_file_deleted_mid_process(db_path):
    log_request(_hit())
    for suffix in ("", "-wal", "-shm"):
        p = db_path.with_name(db_path.name + suffix)
        if p.exists():
            p.unlink()
    assert log_request(_hit()) is not None  # schema re-created lazily
    assert summary(origin=None)["total_requests"] == 1
