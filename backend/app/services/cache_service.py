"""Cache service: decides whether a retrieved candidate counts as a cache
hit, and owns the runtime cache operations (insert, delete, clear) plus
TTL/expiry enforcement at lookup time.

The threshold is read from app.core.config.settings.similarity_threshold -
this module is deliberately the ONLY place a similarity score gets compared
against a threshold, so later code (Task 11's negation guard, Day 3's
five-threshold benchmark sweep) reuses this function instead of
re-implementing or hardcoding the comparison elsewhere.

Task 11's negation guard (app.services.negation_guard) is applied here too,
inside evaluate(), as the one place a candidate goes from "passes threshold"
to "actually safe to serve as a hit" - see evaluate()'s docstring.

Still NOT built here: LLM integration (Day 2) - this module only decides
whether there is a safe cached answer, not what to do on a miss.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

from app.core.config import settings
from app.services import negation_guard
from app.services.embedding_service import embedding_service
from app.services.faq_index_service import faq_index_service
from app.services.vector_search import SearchResult, vector_search_service

# How many extra candidates to fetch beyond top_k, so that filtering out
# expired entries still leaves top_k genuinely-alive candidates to consider
# (rather than just shrinking the result list when something expires).
_EXPIRY_FILTER_MARGIN = 3


@dataclass
class ThresholdDecision:
    """The outcome of running a query through retrieval + threshold validation."""

    query_text: str
    threshold: float
    candidates: list[SearchResult]
    is_hit: bool
    match: SearchResult | None
    negation_blocked: bool = False
    """True if a candidate cleared the similarity threshold but was then
    vetoed by Task 11's negation guard - distinct from is_hit=False due to
    no candidate clearing threshold at all. Useful for Task 12 testing and
    Day 3 evaluation diagnostics."""
    margin_blocked: bool = False
    """True if the top FAQ candidate cleared the threshold but its lead over
    the best competing FAQ was below min_top_margin (Day 3 Step 4(b))."""


def _is_expired(metadata: dict, now: float) -> bool:
    """FAQ entries have no "expires_at" key (they never expire). Runtime
    cache entries always do (set by insert()). Treat a missing key as
    "never expires," not as already-expired.
    """
    expires_at = metadata.get("expires_at")
    return expires_at is not None and expires_at < now


@dataclass
class HitDecision:
    """The single hit/miss rule, applied to an already-retrieved,
    already-expiry-filtered candidate list: the top candidate must clear
    `threshold`, and must not be vetoed by negation_guard.is_negation_mismatch().

    Deliberately smaller than ThresholdDecision - just the outcome, not the
    query/threshold/candidates that produced it (the caller already has
    those)."""

    is_hit: bool
    match: SearchResult | None
    negation_blocked: bool
    margin_blocked: bool = False


def decide_hit(
    query_text: str,
    candidates: list[SearchResult],
    threshold: float,
    min_margin: float = 0.0,
) -> HitDecision:
    """Pure function: given an already-retrieved, already-expiry-filtered
    candidate list (ranked highest-similarity-first), decide hit or miss.

    No retrieval, no settings lookup, no clock - only these three
    arguments, so the same (query_text, candidates, threshold) always
    produces the same HitDecision. This is what lets Day 3's benchmark
    embed+search a query ONCE and then apply all five candidate thresholds
    to that one candidate list, instead of re-querying ChromaDB per
    threshold (see PROJECT_PLAN.md's Day 3 decision log: "retrieval is
    threshold-independent").

    The negation guard (Task 11) is only ever consulted once the top
    candidate has already cleared `threshold` - it can only turn a pass
    into a block, never create a hit on its own (see negation_guard.py).

    Margin gate (Day 3 Step 4(b), `min_margin` > 0): a candidate that passed
    the threshold and the negation guard is still a miss when its lead over
    the best *competing FAQ* is strictly below `min_margin`. Only FAQ-source
    candidates take part: runtime (generated) entries are near-duplicates of
    FAQs by construction, so they neither count as competitors nor get gated
    themselves. Negation takes precedence (it is checked first), so a
    negation-blocked query is never reported as margin-blocked. Default 0.0
    disables the gate, so existing callers behave exactly as before.
    """
    if not candidates:
        return HitDecision(is_hit=False, match=None, negation_blocked=False)

    best = candidates[0]  # already ranked highest-similarity-first
    passes_threshold = best.similarity >= threshold

    negation_blocked = False
    margin_blocked = False
    is_hit = passes_threshold
    if passes_threshold and negation_guard.is_negation_mismatch(
        query_text, best.document
    ):
        # Threshold passed, but Task 11's guard vetoes it: the query
        # negates a cancel/return intent that this candidate affirms.
        is_hit = False
        negation_blocked = True
    elif passes_threshold and min_margin > 0 and best.metadata.get("source") == "faq":
        faq_candidates = [c for c in candidates if c.metadata.get("source") == "faq"]
        if len(faq_candidates) >= 2:
            # round() avoids float noise at the exact boundary (0.90 - 0.875).
            lead = round(best.similarity - faq_candidates[1].similarity, 6)
            if lead < min_margin:
                is_hit = False
                margin_blocked = True

    return HitDecision(
        is_hit=is_hit,
        match=best if is_hit else None,
        negation_blocked=negation_blocked,
        margin_blocked=margin_blocked,
    )


def evaluate(
    query_text: str,
    top_k: int = 3,
    threshold: float | None = None,
    source: str | None = None,
) -> ThresholdDecision:
    """Retrieve the top_k *non-expired* candidates for query_text and apply
    the similarity threshold + negation guard to the best one (via
    decide_hit() - see its docstring for the single hit/miss rule).

    source: optional retrieval filter, "faq" (frozen FAQ corpus only) or
    "cache" (runtime entries only); None (default) searches everything.
    Day 3's evaluation uses "faq" so generated entries cannot affect it.

    threshold defaults to settings.similarity_threshold (the app's single
    configured value) but can be overridden per call - this is what lets
    Day 3's benchmark sweep the five candidate thresholds (0.75, 0.80, 0.85,
    0.90, 0.95) by passing different values in, without touching this
    function's logic.

    Returns a ThresholdDecision with the full (already expiry-filtered)
    candidate list attached, not just the pass/fail outcome - needed later
    for diagnosing false positives/negatives during evaluation.
    """
    effective_threshold = (
        settings.similarity_threshold if threshold is None else threshold
    )
    now = time.time()

    # Over-fetch so that excluding expired entries still leaves up to
    # top_k genuinely live candidates, instead of silently returning fewer.
    # Expired entries are already excluded inside the search (so they can't
    # take a top_k slot); the Python check below is a defensive second pass
    # for entries that expire between the query and now.
    raw_candidates = vector_search_service.search(
        query_text, top_k=top_k * _EXPIRY_FILTER_MARGIN, source=source
    )
    live = [c for c in raw_candidates if not _is_expired(c.metadata, now)]
    candidates = live[:top_k]

    # The margin gate needs the best *competing FAQ*, which live generated
    # entries could otherwise crowd out of the top_k slice (Step 6 gap 4).
    # So the decision sees the wider live list; the returned candidates stay
    # trimmed to top_k. decide_hit() only reads live[0] and the FAQ runner-up.
    decision = decide_hit(
        query_text, live, effective_threshold, settings.min_top_margin
    )

    return ThresholdDecision(
        query_text=query_text,
        threshold=effective_threshold,
        candidates=candidates,
        is_hit=decision.is_hit,
        match=decision.match,
        negation_blocked=decision.negation_blocked,
        margin_blocked=decision.margin_blocked,
    )


@dataclass
class CacheLookupResult:
    """A full cache lookup, with timing attached.

    lookup_latency_ms is the retrieval+threshold time the plan asks to
    record separately from total response latency. Total latency (lookup
    time plus LLM generation time on a miss) is Day 2's job once the LLM
    service exists - this only measures the part that exists today.
    """

    decision: ThresholdDecision
    lookup_latency_ms: float


def lookup(
    query_text: str,
    top_k: int = 3,
    threshold: float | None = None,
    source: str | None = None,
) -> CacheLookupResult:
    """Run a full cache lookup (retrieval + expiry filtering + threshold)
    and time how long it took. `source` is passed through to evaluate().
    """
    start = time.perf_counter()
    decision = evaluate(query_text, top_k=top_k, threshold=threshold, source=source)
    elapsed_ms = (time.perf_counter() - start) * 1000
    return CacheLookupResult(decision=decision, lookup_latency_ms=elapsed_ms)


def insert(
    question: str,
    answer: str,
    category: str,
    language: str,
    cache_eligible: bool = True,
    ttl_seconds: int | None = None,
) -> str:
    """Insert a new runtime cache entry (e.g. a freshly-generated LLM answer,
    once Day 2 wires that up).

    Encoded with encode_passages() - this is document-side text being added
    to the searchable collection, same treatment as FAQ text (see
    embedding_service.py's prefix distinction).

    Tagged source="cache" (vs. the FAQ corpus's source="faq") so clear()
    can protect the FAQ corpus by default - see clear()'s docstring.

    Returns the new entry's ID (format "CACHE-<12 hex chars>").
    """
    entry_id = f"CACHE-{uuid.uuid4().hex[:12]}"
    now = time.time()
    ttl = settings.cache_ttl_seconds if ttl_seconds is None else ttl_seconds
    embedding = embedding_service.encode_passages([question])[0]

    collection = faq_index_service.get_collection()
    collection.upsert(
        ids=[entry_id],
        embeddings=[embedding.tolist()],
        documents=[question],
        metadatas=[
            {
                "category": category,
                "answer": answer,
                "language": language,
                "cache_eligible": cache_eligible,
                "source": "cache",
                "created_at": now,
                "expires_at": now + ttl,
            }
        ],
    )
    return entry_id


def delete(entry_id: str) -> bool:
    """Delete one entry by ID. Returns True if it existed, False otherwise."""
    collection = faq_index_service.get_collection()
    existing = collection.get(ids=[entry_id])
    if not existing["ids"]:
        return False
    collection.delete(ids=[entry_id])
    return True


def clear(include_faqs: bool = False) -> int:
    """Clear cache entries.

    By default (include_faqs=False), only deletes runtime-inserted cache
    entries (source=="cache") and leaves the frozen FAQ corpus
    (source=="faq") untouched - deleting FAQ content by accident via a
    "clear cache" action would be a bad, silent failure mode, and is a
    deliberate product decision, not a default behaviour.

    Pass include_faqs=True for a true full wipe (e.g. a dev reset script) -
    the FAQ corpus can always be rebuilt afterwards via
    scripts/build_faq_index.py.

    Returns the number of entries deleted.
    """
    collection = faq_index_service.get_collection()

    if include_faqs:
        all_ids = collection.get()["ids"]
        if not all_ids:
            return 0
        collection.delete(ids=all_ids)
        return len(all_ids)

    to_delete = collection.get(where={"source": "cache"})
    ids = to_delete["ids"]
    if not ids:
        return 0
    collection.delete(ids=ids)
    return len(ids)



def delete_runtime_entry(entry_id: str) -> str:
    """Delete one entry by ID, but only if it is a runtime cache entry.

    Used by the HTTP layer (DELETE /api/v1/cache/entries/{id}). Unlike
    delete(), this refuses to remove the frozen FAQ corpus, consistent with
    clear()'s default of protecting FAQs.

    Returns one of: "deleted", "not_found", "protected".
    """
    collection = faq_index_service.get_collection()
    existing = collection.get(ids=[entry_id], include=["metadatas"])
    if not existing["ids"]:
        return "not_found"
    metadata = (existing["metadatas"] or [{}])[0] or {}
    if metadata.get("source") != "cache":
        return "protected"
    collection.delete(ids=[entry_id])
    return "deleted"


def list_entries(source: str | None = None) -> list[dict]:
    """List entries in the collection (newest first for generated entries,
    FAQs after). source: "faq", "cache", or None for both.

    Each dict has: id, question, answer, category, language, source,
    created_at, expires_at, expired. FAQ entries have created_at/expires_at
    of None and are never expired.
    """
    collection = faq_index_service.get_collection()
    kwargs: dict = {"include": ["documents", "metadatas"]}
    if source is not None:
        kwargs["where"] = {"source": source}
    raw = collection.get(**kwargs)

    now = time.time()
    entries = []
    for entry_id, doc, meta in zip(raw["ids"], raw["documents"], raw["metadatas"]):
        meta = meta or {}
        entries.append(
            {
                "id": entry_id,
                "question": doc,
                "answer": meta.get("answer"),
                "category": meta.get("category"),
                "language": meta.get("language"),
                "source": meta.get("source"),
                "created_at": meta.get("created_at"),
                "expires_at": meta.get("expires_at"),
                "expired": _is_expired(meta, now),
            }
        )
    entries.sort(key=lambda e: (e["created_at"] is None, -(e["created_at"] or 0)))
    return entries


def stats() -> dict:
    """Cache-content statistics derived from the collection itself.

    Request-based metrics (hit rate, latency, LLM calls avoided) are NOT
    here - they come from the SQLite request log (Task 7).
    """
    entries = list_entries()
    generated = [e for e in entries if e["source"] == "cache"]
    return {
        "total_entries": len(entries),
        "faq_entries": sum(1 for e in entries if e["source"] == "faq"),
        "generated_entries": len(generated),
        "expired_entries": sum(1 for e in generated if e["expired"]),
        "similarity_threshold": settings.similarity_threshold,
        "cache_ttl_seconds": settings.cache_ttl_seconds,
    }
