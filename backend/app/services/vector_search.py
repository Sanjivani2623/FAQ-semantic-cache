"""Vector search service: given a user query, return the top-k most similar
entries from the shared ChromaDB collection, with IDs, cosine similarity
scores, and metadata.

This is deliberately a thin, stateless layer over the collection that
faq_index_service.py manages. It does NOT apply a threshold or decide
hit/miss - that is Task 9/10's cache_service job. Its only responsibility is
retrieval: "given this query, what are the closest matches and how close are
they" - so the caller can apply whatever policy it needs on top.

The collection this searches is the same one faq_index_service builds (named
"faqs" today). Per PROJECT_PLAN.md, ChromaDB "collapses the vector index and
the metadata store into one component" and acts as "the initial cache" -
newly-cached LLM answers (Task 10) will be upserted into this same
collection, not a separate one, so this search will naturally cover both FAQ
entries and cache entries once that exists.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from app.services.embedding_service import embedding_service
from app.services.faq_index_service import faq_index_service


@dataclass
class SearchResult:
    """One retrieval hit: a candidate entry and how similar it is to the query."""

    id: str
    similarity: float
    document: str
    metadata: dict = field(default_factory=dict)


@dataclass
class TimedSearch:
    """A retrieval result plus where the time went (milliseconds).

    embed_ms: time to embed the query text (the model forward pass).
    query_ms: time spent in the vector store (ChromaDB): the entry-count /
    filtered-count check plus the nearest-neighbour query. Includes the
    one-off cost of opening the collection if this is the first call.
    Parsing the raw result into SearchResult objects is not timed.
    embed_ms is 0.0 (nothing was embedded) when there are no entries to search.
    """

    results: list["SearchResult"]
    embed_ms: float
    query_ms: float


class VectorSearchService:
    """Stateless wrapper around the shared ChromaDB collection for query-time lookups."""

    def search(
        self, query_text: str, top_k: int = 3, source: str | None = None
    ) -> list[SearchResult]:
        """Return up to top_k closest entries to query_text, ranked by
        cosine similarity (highest first). Thin wrapper over search_timed()
        that discards the timings, so there is exactly one retrieval
        implementation. See search_timed() for the full contract.
        """
        return self.search_timed(query_text, top_k=top_k, source=source).results

    def search_timed(
        self, query_text: str, top_k: int = 3, source: str | None = None
    ) -> TimedSearch:
        """Same retrieval as search(), also reporting embedding time and
        vector-store time separately (Day 3: the benchmark must not lump them
        together). Returns up to top_k closest entries, ranked by cosine
        similarity (highest first).

        source: optional metadata filter ("faq" for the frozen FAQ corpus,
        "cache" for runtime-generated entries). None (the default) searches
        everything, exactly as before. Day 3's evaluation passes "faq" so
        generated cache entries can never influence evaluation results.

        Returns an empty list if the collection has no entries yet - an
        empty index must not raise, per PROJECT_PLAN's vector search
        requirements.

        Note: this does not yet filter out expired/deleted entries. No
        collection entry has expiry metadata until Task 10 (cache
        hit/miss + TTL) adds cached LLM answers with an expiry timestamp;
        today's entries are all permanent FAQ records. That filtering will
        be added here (or as a metadata `where` filter) once expiry
        metadata exists - tracked, not forgotten.
        """
        store_start = time.perf_counter()
        collection = faq_index_service.get_collection()
        where = {"source": source} if source is not None else None
        if where is None:
            existing_count = collection.count()
        else:
            existing_count = len(collection.get(where=where, include=[])["ids"])
        query_ms = (time.perf_counter() - store_start) * 1000
        if existing_count == 0:
            return TimedSearch(results=[], embed_ms=0.0, query_ms=query_ms)

        # Can't request more neighbors than exist (in the filtered set, if filtered).
        n_results = min(top_k, existing_count)

        embed_start = time.perf_counter()
        query_embedding = embedding_service.encode_queries([query_text])
        embed_ms = (time.perf_counter() - embed_start) * 1000

        query_kwargs: dict = {
            "query_embeddings": query_embedding.tolist(),
            "n_results": n_results,
            "include": ["documents", "distances", "metadatas"],
        }
        if where is not None:
            query_kwargs["where"] = where
        chroma_start = time.perf_counter()
        raw = collection.query(**query_kwargs)
        query_ms += (time.perf_counter() - chroma_start) * 1000

        results = []
        for rid, doc, dist, meta in zip(
            raw["ids"][0], raw["documents"][0], raw["distances"][0], raw["metadatas"][0]
        ):
            # Chroma's "cosine" space returns distance = 1 - cosine_similarity.
            similarity = 1 - dist
            results.append(
                SearchResult(id=rid, similarity=similarity, document=doc, metadata=meta)
            )
        return TimedSearch(results=results, embed_ms=embed_ms, query_ms=query_ms)


# Module-level singleton, imported wherever retrieval is needed.
vector_search_service = VectorSearchService()
