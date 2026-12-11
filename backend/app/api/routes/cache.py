"""Cache management endpoints (Day 2, Task 6).

DELETE /api/v1/cache/entries/{id} - remove one generated cache entry.
POST   /api/v1/cache/clear        - remove all generated cache entries.
GET    /api/v1/cache/entries      - list entries (filter by source: all/cache/faq).
GET    /api/v1/cache/stats        - cache-content counts (total/faq/generated/expired)
                                     plus the active threshold and TTL.
POST   /api/v1/cache/lookup       - hit/miss decision (no Gemini, no cache write-back);
                                     feeds the Chat Playground. A HIT logs one "chat"
                                     request-log row (so analytics counts it); a miss
                                     logs nothing here - the follow-up POST /chat
                                     ("Ask Gemini") logs the miss.

Delete and clear only ever touch runtime cache entries (source == "cache").
The frozen FAQ corpus is protected: deleting an FAQ ID returns 403, and
clear never removes FAQs. TTL expiry itself is enforced at lookup time in
cache_service.evaluate(), so expired entries can never be served as hits -
entries/stats report an `expired` flag for visibility, but do not filter
expired entries out of the listing or counts.
"""
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

# Shared with POST /chat so a lookup hit is logged (and redacted) exactly like
# a /chat hit.
from app.api.routes.chat import _write_request_log
from app.core.config import settings
from app.schemas.cache import (
    CacheEntriesResponse,
    CacheEntry,
    CacheStatsResponse,
    ClearCacheResponse,
    DeleteEntryResponse,
    LookupCandidate,
    LookupRequest,
    LookupResponse,
)
from app.services import cache_service

router = APIRouter()


@router.post("/cache/lookup", response_model=LookupResponse)
def lookup_cache(
    request: LookupRequest, background_tasks: BackgroundTasks
) -> LookupResponse:
    """Cache decision for the Chat Playground: the same lookup POST /chat
    starts with, but it stops there. No Gemini call and no write-back of a
    generated entry.

    Request log: a HIT writes one "chat"-origin row (background task, after
    the response), so the Playground's hits reach analytics. A miss writes
    nothing here - if the user then presses "Ask Gemini", POST /chat logs that
    miss. That way every question ends up as exactly one row, never two."""
    result = cache_service.lookup(request.query)
    decision = result.decision
    top = decision.candidates[0] if decision.candidates else None
    match = decision.match
    if decision.is_hit and match is not None:
        background_tasks.add_task(
            _write_request_log,
            request.query,
            dict(
                threshold=decision.threshold,
                top_candidate_id=top.id if top else None,
                top_similarity=top.similarity if top else None,
                negation_blocked=decision.negation_blocked,
                lookup_latency_ms=result.lookup_latency_ms,
                cache_hit=True,
                matched_id=match.id,
                matched_source=match.metadata.get("source"),
                total_latency_ms=result.lookup_latency_ms,
            ),
        )
    return LookupResponse(
        query=request.query,
        cache_hit=decision.is_hit,
        answer=match.metadata.get("answer") if match else None,
        matched_id=match.id if match else None,
        top_similarity=top.similarity if top else None,
        threshold=decision.threshold,
        min_top_margin=settings.min_top_margin,
        negation_blocked=decision.negation_blocked,
        margin_blocked=decision.margin_blocked,
        candidates=[
            LookupCandidate(
                id=c.id,
                question=c.document,
                similarity=c.similarity,
                source=c.metadata.get("source"),
                category=c.metadata.get("category"),
            )
            for c in decision.candidates
        ],
        lookup_latency_ms=result.lookup_latency_ms,
    )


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
