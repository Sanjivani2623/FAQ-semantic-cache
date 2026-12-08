"""Pydantic schemas for POST /api/v1/chat.

Kept deliberately small and flat (no nested "match" object) so the
frontend's TypeScript types can mirror this 1:1 later, per the project
plan's Chat Playground requirements (HIT/MISS, similarity score, latency,
matched entry).
"""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

# Upper bound on a user question. Support questions are short; without a cap,
# arbitrarily large input would be sent to the embedding model and (on a
# miss) to Gemini, which is both a cost and an abuse surface. Matches the
# length the request log truncates stored query text to.
MAX_QUERY_CHARS = 500


class ChatRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=1,
        max_length=MAX_QUERY_CHARS,
        description="The user's question (non-blank, at most 500 characters).",
    )

    @field_validator("query")
    @classmethod
    def query_must_not_be_blank(cls, value: str) -> str:
        # min_length=1 alone accepts "   " (length 3). A whitespace-only
        # query carries no question, so reject it before any embedding or
        # LLM work. The value is returned unchanged - not stripped - so the
        # response keeps echoing exactly what the user sent.
        if not value.strip():
            raise ValueError("query must not be blank")
        return value


class ChatResponse(BaseModel):
    query: str
    cache_hit: bool

    # Populated on a cache hit (from the matched FAQ/cache entry metadata),
    # or on a miss once Gemini returns an answer (Task 3). `similarity`,
    # `matched_id`, `category` stay None on a miss - there is no single
    # matched entry to report, only (optionally) near-miss context.
    answer: str | None = None
    similarity: float | None = None
    matched_id: str | None = None
    category: str | None = None

    # Miss-path only: whether a near-miss candidate's answer was used as
    # hedge context for the Gemini call (see llm_service.py), and which
    # entry that was - lets the frontend show "answered with related
    # context" instead of presenting it as an ordinary fresh LLM answer.
    used_near_miss_context: bool = False
    near_miss_id: str | None = None

    # Set if the Gemini call itself failed (rate limit, timeout, provider
    # error) - `answer` still carries a safe user-facing fallback message
    # in that case, this field is for logging/debugging, not display.
    error: str | None = None

    # Miss-path only (Task 5): the ID of the new cache entry if this
    # generated answer was eligible and stored, or the machine-readable
    # reason it was not (see cache_eligibility.py / "store_disabled" /
    # "insert_failed"). Both None on a hit.
    stored_entry_id: str | None = None
    not_stored_reason: str | None = None

    # Retrieval+threshold time, LLM generation time (None on a hit - no
    # LLM call made), and the total. Kept as three separate fields instead
    # of collapsing lookup+llm into "total" only, per the project plan's
    # requirement to record LLM latency separately from lookup latency.
    lookup_latency_ms: float
    llm_latency_ms: float | None = None
    total_latency_ms: float
