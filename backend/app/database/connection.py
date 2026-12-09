"""SQLite connection helper and schema for request/performance logging.

Day 2 Task 7. Uses the stdlib sqlite3 module (no ORM, no new dependency).

Design notes:
- One short-lived connection per call. FastAPI runs sync endpoints in a
  threadpool, and sqlite3 connections are not thread-shareable by default,
  so a connection per call avoids cross-thread errors entirely.
- WAL journal mode, so analytics reads do not block request-log writes.
- The schema is created lazily on first use (CREATE TABLE IF NOT EXISTS),
  so it works whether or not the app's startup event ran (TestClient only
  runs startup events when used as a context manager).
- PRAGMA user_version records the schema version, so a future change can
  detect and migrate an older file instead of guessing.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.config import settings

_BACKEND_DIR = Path(__file__).resolve().parents[2]

SCHEMA_VERSION = 2

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS request_log (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at             REAL    NOT NULL,
    origin                 TEXT    NOT NULL DEFAULT 'chat',
    query_text             TEXT,
    cache_hit              INTEGER NOT NULL,
    threshold              REAL    NOT NULL,
    top_candidate_id       TEXT,
    top_similarity         REAL,
    matched_id             TEXT,
    matched_source         TEXT,
    negation_blocked       INTEGER NOT NULL DEFAULT 0,
    used_near_miss_context INTEGER NOT NULL DEFAULT 0,
    near_miss_id           TEXT,
    llm_error              TEXT,
    prompt_tokens          INTEGER,
    completion_tokens      INTEGER,
    stored_entry_id        TEXT,
    not_stored_reason      TEXT,
    lookup_latency_ms      REAL    NOT NULL,
    llm_latency_ms         REAL,
    total_latency_ms       REAL    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_request_log_created_at
    ON request_log(created_at);

-- Day 3 Task 2: one row per evaluation benchmark run. Never written to by
-- /chat (that's request_log's job) - only by app/database/eval_log.py,
-- called from POST /api/v1/evaluate.
CREATE TABLE IF NOT EXISTS eval_run (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at         REAL    NOT NULL,
    embedding_model    TEXT    NOT NULL,
    dataset_size       INTEGER NOT NULL,
    total_positives    INTEGER NOT NULL,
    total_negatives    INTEGER NOT NULL,
    repetitions        INTEGER NOT NULL,
    top_k              INTEGER NOT NULL,
    platform           TEXT    NOT NULL,
    processor          TEXT    NOT NULL,
    cpu_count          INTEGER,
    avg_embed_ms       REAL    NOT NULL,
    p95_embed_ms       REAL    NOT NULL,
    avg_query_ms       REAL    NOT NULL,
    p95_query_ms       REAL    NOT NULL,
    avg_total_ms       REAL    NOT NULL,
    p95_total_ms       REAL    NOT NULL,
    latency_samples    INTEGER NOT NULL
);

-- One row per threshold tested within one eval_run. Latency is NOT
-- repeated here (it is threshold-independent - see evaluation/benchmark.py's
-- module docstring); it lives once on the parent eval_run row.
CREATE TABLE IF NOT EXISTS eval_result (
    id                            INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id                        INTEGER NOT NULL REFERENCES eval_run(id),
    threshold                     REAL    NOT NULL,
    true_positives                INTEGER NOT NULL,
    false_positives                INTEGER NOT NULL,
    false_negatives                INTEGER NOT NULL,
    true_negatives                INTEGER NOT NULL,
    wrong_match_hits               INTEGER NOT NULL,
    precision                      REAL,
    recall                         REAL,
    hit_rate                       REAL    NOT NULL,
    false_positive_examples_json  TEXT    NOT NULL,
    false_negative_examples_json  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_eval_result_run_id
    ON eval_result(run_id);
"""

_init_lock = threading.Lock()
_initialized: set[str] = set()


def get_db_path() -> Path:
    """Resolve the configured DB path. Relative paths are anchored to the
    backend/ directory, not the current working directory.
    """
    path = Path(settings.request_log_db_path)
    if not path.is_absolute():
        path = _BACKEND_DIR / path
    return path


def init_db(path: Path | None = None) -> Path:
    """Create the DB file and schema if missing (idempotent). Returns the path."""
    path = path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(_SCHEMA_SQL)
        if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
    finally:
        conn.close()
    # Only marked initialized after everything above succeeded.
    with _init_lock:
        _initialized.add(str(path))
    return path


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a connection that commits on success, rolls back on error, and
    is always closed. Ensures the schema exists first.
    """
    path = get_db_path()
    # The exists() check also recovers if the file was deleted while the
    # process kept running (e.g. a dev resetting the log).
    if str(path) not in _initialized or not path.exists():
        init_db(path)
    conn = sqlite3.connect(path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
