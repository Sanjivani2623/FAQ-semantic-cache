"""Cache management endpoints (Day 2, Task 6).

DELETE /api/v1/cache/entries/{id} - remove one generated cache entry.
POST   /api/v1/cache/clear        - remove all generated cache entries.
GET    /api/v1/cache/entries      - list entries (filter by source: all/cache/faq).
GET    /api/v1/cache/stats        - cache-content counts (total/faq/generated/expired)
                                     plus the active threshold and TTL.

Delete and clear only ever touch runtime cache entries (source == "cache").
The frozen FAQ corpus is protected: deleting an FAQ ID returns 403, and
clear never removes FAQs. TTL expiry itself is enforced at lookup time in
cache_service.evaluate(), so expired entries can never be served as hits -
entries/stats report an `expired` flag for visibility, but do not filter
expired entries out of the listing or counts.
"""
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.schemas.cache import (
    CacheEntriesResponse,
    CacheEntry,
    CacheStatsResponse,
    ClearCacheResponse,
    DeleteEntryResponse,
)
from app.services import cache_service

router = APIRouter()


@router.delete("/cache/entries/{entry_id}", response_model=DeleteEntryResponse)
def delete_cache_entry(entry_id: str) -> DeleteEntryResponse:
    outcome = cache_service.delete_runtime_entry(entry_id)
    if outcome == "not_found":
        raise HTTPException(status_code=404, detail=f"Cache entry '{entry_id}' not found.")
    if outcome == "protected":
        raise HTTPException(
            status_code=403,
            detail=f"'{entry_id}' is part of the protected FAQ corpus and cannot be deleted.",
        )
    return DeleteEntryResponse(deleted=True, entry_id=entry_id)


@router.post("/cache/clear", response_model=ClearCacheResponse)
def clear_cache() -> ClearCacheResponse:
    return ClearCacheResponse(deleted=cache_service.clear())


@router.get("/cache/entries", response_model=CacheEntriesResponse)
def list_cache_entries(
    source: Literal["all", "cache", "faq"] = Query(
        "all", description="Filter: generated cache entries, FAQ corpus, or both."
    ),
) -> CacheEntriesResponse:
    raw = cache_service.list_entries(None if source == "all" else source)
    return CacheEntriesResponse(count=len(raw), entries=[CacheEntry(**e) for e in raw])


@router.get("/cache/stats", response_model=CacheStatsResponse)
def cache_stats() -> CacheStatsResponse:
    return CacheStatsResponse(**cache_service.stats())
