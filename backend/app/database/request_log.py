"""Request/performance log: write one row per chat request, read it back as
analytics. Day 2 Task 7.

`log_request()` never raises - a logging failure must not turn a good answer
into a 500 (same philosophy as chat.py's `insert_failed` handling).

`summary()` computes everything from the real rows, nothing hardcoded. The
definitions used, stated explicitly so dashboard numbers can be defended:
- hit_rate           = cache_hits / total_requests (None when no requests)
- llm_calls_made     = rows with a recorded llm_latency_ms (includes calls
                       that errored - the provider was still called)
- llm_calls_avoided  = cache_hits, on the assumption each hit would otherwise
                       have caused exactly one LLM call (the plan's definition)
- P95                = nearest-rank percentile of total_latency_ms
- token sums         = provider-reported values only, summed over the rows
                       that have them; no estimates (see requests_with_token_data)

Query text is expected to arrive ALREADY redacted by the caller (None if the
cache-eligibility PII/specificity checks flagged it). It is additionally
truncated to MAX_QUERY_CHARS here as a size bound.
"""
from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, fields

from app.database.connection import get_connection

logger = logging.getLogger(__name__)

MAX_QUERY_CHARS = 500


@dataclass
class RequestLogRecord:
    # Required: present on every request, hit or miss.
    cache_hit: bool
    threshold: float
    lookup_latency_ms: float
    total_latency_ms: float

    query_text: str | None = None
    origin: str = "chat"
    top_candidate_id: str | None = None
    top_similarity: float | None = None
    matched_id: str | None = None
    matched_source: str | None = None
    negation_blocked: bool = False

    # Miss path only.
    used_near_miss_context: bool = False
    near_miss_id: str | None = None
    llm_error: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    stored_entry_id: str | None = None
    not_stored_reason: str | None = None
    llm_latency_ms: float | None = None

    # Filled with time.time() at insert if left None.
    created_at: float | None = None


# Built from the dataclass so the INSERT can never drift out of sync with it
# (column names in the table match the field names exactly).
_COLUMNS = [f.name for f in fields(RequestLogRecord)]
_INSERT_SQL = (
    f"INSERT INTO request_log ({', '.join(_COLUMNS)}) "
    f"VALUES ({', '.join(':' + c for c in _COLUMNS)})"
)


def log_request(record: RequestLogRecord) -> int | None:
    """Insert one row. Returns the new row id, or None if logging failed."""
    try:
        values = {c: getattr(record, c) for c in _COLUMNS}
        if values["created_at"] is None:
            values["created_at"] = time.time()
        if values["query_text"] is not None:
            values["query_text"] = values["query_text"][:MAX_QUERY_CHARS]
        with get_connection() as conn:
            cursor = conn.execute(_INSERT_SQL, values)
            return cursor.lastrowid
    except Exception:
        logger.exception("Failed to write request log row")
        return None


def _percentile_nearest_rank(values: list[float], pct: float) -> float | None:
    """Nearest-rank percentile: the smallest value such that at least pct%
    of values are <= it. SQLite has no percentile function, so this is done
    in Python. Returns None for an empty list.
    """
    if not values:
        return None
    ordered = sorted(values)
    rank = math.ceil(pct / 100 * len(ordered))
    return ordered[max(rank, 1) - 1]


def summary(origin: str | None = "chat", since: float | None = None) -> dict:
    """Aggregate metrics from the log.

    origin: filter to one origin (default "chat", so Day 3 eval/benchmark
    runs tagged differently don't skew the dashboard); None = all origins.
    since: optional unix-epoch lower bound on created_at.
    """
    clauses: list[str] = []
    params: dict = {}
    if origin is not None:
        clauses.append("origin = :origin")
        params["origin"] = origin
    if since is not None:
        clauses.append("created_at >= :since")
        params["since"] = since
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""

    with get_connection() as conn:
        row = conn.execute(
            f"""
            SELECT
                COUNT(*)                                              AS total,
                COALESCE(SUM(cache_hit), 0)                           AS hits,
                COALESCE(SUM(llm_latency_ms IS NOT NULL), 0)          AS llm_calls,
                AVG(total_latency_ms)                                 AS avg_total,
                AVG(lookup_latency_ms)                                AS avg_lookup,
                AVG(llm_latency_ms)                                   AS avg_llm,
                AVG(CASE WHEN cache_hit = 1 THEN total_latency_ms END) AS avg_hit,
                AVG(CASE WHEN cache_hit = 0 THEN total_latency_ms END) AS avg_miss,
                SUM(prompt_tokens)                                    AS prompt_tokens,
                SUM(completion_tokens)                                AS completion_tokens,
                COUNT(prompt_tokens)                                  AS token_rows
            FROM request_log {where}
            """,
            params,
        ).fetchone()
        latencies = [
            r[0]
            for r in conn.execute(
                f"SELECT total_latency_ms FROM request_log {where}", params
            )
        ]

    total = row["total"]
    hits = row["hits"]
    return {
        "total_requests": total,
        "cache_hits": hits,
        "cache_misses": total - hits,
        "hit_rate": (hits / total) if total else None,
        "llm_calls_made": row["llm_calls"],
        "llm_calls_avoided": hits,
        "avg_total_latency_ms": row["avg_total"],
        "p95_total_latency_ms": _percentile_nearest_rank(latencies, 95),
        "avg_lookup_latency_ms": row["avg_lookup"],
        "avg_llm_latency_ms": row["avg_llm"],
        "avg_hit_latency_ms": row["avg_hit"],
        "avg_miss_latency_ms": row["avg_miss"],
        "total_prompt_tokens": row["prompt_tokens"],
        "total_completion_tokens": row["completion_tokens"],
        "requests_with_token_data": row["token_rows"],
    }


def recent(limit: int = 50, origin: str | None = None) -> list[dict]:
    """Most recent rows first, as plain dicts (for verification and Day 3)."""
    where = "WHERE origin = :origin" if origin is not None else ""
    params: dict = {"limit": limit}
    if origin is not None:
        params["origin"] = origin
    with get_connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM request_log {where} ORDER BY id DESC LIMIT :limit",
            params,
        ).fetchall()
    return [dict(r) for r in rows]
