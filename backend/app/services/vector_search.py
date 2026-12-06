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


class VectorSearchService:
    """Stateless wrapper around the shared ChromaDB collection for query-time lookups."""

    def search(self, query_text: str, top_k: int = 3) -> list[SearchResult]:
        """Return up to top_k closest entries to query_text, ranked by
        cosine similarity (highest first).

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
        collection = faq_index_service.get_collection()
        existing_count = collection.count()
        if existing_count == 0:
            return []

        # Can't request more neighbors than exist in the collection.
        n_results = min(top_k, existing_count)

        query_embedding = embedding_service.encode_queries([query_text])
        raw = collection.query(
            query_embeddings=query_embedding.tolist(),
            n_results=n_results,
            include=["documents", "distances", "metadatas"],
        )

        results = []
        for rid, doc, dist, meta in zip(
            raw["ids"][0], raw["documents"][0], raw["distances"][0], raw["metadatas"][0]
        ):
            # Chroma's "cosine" space returns distance = 1 - cosine_similarity.
            similarity = 1 - dist
            results.append(
                SearchResult(id=rid, similarity=similarity, document=doc, metadata=meta)
            )
        return results


# Module-level singleton, imported wherever retrieval is needed.
vector_search_service = VectorSearchService()
