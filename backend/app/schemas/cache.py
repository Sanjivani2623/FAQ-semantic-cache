"""Schemas for the cache management endpoints (Task 6)."""
from pydantic import BaseModel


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
