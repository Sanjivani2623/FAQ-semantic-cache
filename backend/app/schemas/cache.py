"""Schemas for the cache management endpoints (Task 6) and the read-only
lookup endpoint (Day 3 Step 7, for the Chat Playground)."""
from pydantic import BaseModel

from app.schemas.chat import ChatRequest


class DeleteEntryResponse(BaseModel):
    deleted: bool
    entry_id: str


class ClearCacheResponse(BaseModel):
    deleted: int
    """Number of runtime cache entries removed. The FAQ corpus is never
    included - it is protected by cache_service.clear()'s default."""


class CacheEntry(BaseModel):
    id: str
    question: str
    answer: str | None = None
    category: str | None = None
    language: str | None = None
    source: str | None = None
    """"cache" (generated, deletable) or "faq" (protected corpus)."""
    created_at: float | None = None
    expires_at: float | None = None
    expired: bool = False


class CacheEntriesResponse(BaseModel):
    count: int
    entries: list[CacheEntry]


class CacheStatsResponse(BaseModel):
    total_entries: int
    faq_entries: int
    generated_entries: int
    expired_entries: int
    similarity_threshold: float
    cache_ttl_seconds: int


class LookupRequest(ChatRequest):
    """Same validation as POST /chat (non-blank, at most 500 characters)."""


class LookupCandidate(BaseModel):
    id: str
    question: str
    similarity: float
    source: str | None = None
    """"faq" or "cache"."""
    category: str | None = None


class LookupResponse(BaseModel):
    """Result of a cache decision (POST /cache/lookup).

    The same retrieval + threshold + negation guard + margin gate that
    POST /chat runs, but it never calls Gemini and never writes a cache
    entry. A hit also logs one "chat" request-log row (so analytics counts
    it); a miss logs nothing - POST /chat logs the miss if the user asks Gemini.
    """

    query: str
    cache_hit: bool
    answer: str | None = None
    """The cached answer; only set on a hit."""
    matched_id: str | None = None
    """Only set on a hit."""
    top_similarity: float | None = None
    """Similarity of the best candidate, hit or miss (None if nothing was retrieved)."""
    threshold: float
    min_top_margin: float
    negation_blocked: bool
    margin_blocked: bool
    candidates: list[LookupCandidate]
    """Retrieved candidates, best first (at most top_k = 3)."""
    lookup_latency_ms: float
