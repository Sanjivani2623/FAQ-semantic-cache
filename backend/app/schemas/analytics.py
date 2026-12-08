"""Schema for GET /api/v1/analytics/summary (Day 2, Task 7c).

Mirrors request_log.summary() 1:1. Every average/percentile/rate is
nullable: with no logged requests there is nothing to average, and returning
0 would be a made-up number the dashboard could mistake for a real one.
"""
from pydantic import BaseModel


class AnalyticsSummaryResponse(BaseModel):
    total_requests: int
    cache_hits: int
    cache_misses: int
    hit_rate: float | None = None
    """cache_hits / total_requests; None when there are no requests."""

    llm_calls_made: int
    """Requests where Gemini was actually called (errored calls included)."""
    llm_calls_avoided: int
    """Equal to cache_hits: each hit would otherwise have caused one call."""

    avg_total_latency_ms: float | None = None
    p95_total_latency_ms: float | None = None
    """Nearest-rank 95th percentile of total response latency."""
    avg_lookup_latency_ms: float | None = None
    avg_llm_latency_ms: float | None = None
    avg_hit_latency_ms: float | None = None
    avg_miss_latency_ms: float | None = None

    total_prompt_tokens: int | None = None
    total_completion_tokens: int | None = None
    requests_with_token_data: int
    """Token totals are provider-reported and summed only over this many
    requests (hits and failed calls have none). Not an estimate of savings."""
