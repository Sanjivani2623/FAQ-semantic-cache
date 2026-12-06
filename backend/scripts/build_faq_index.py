"""One-off script: build the FAQ ChromaDB collection and verify the result.

Run after any edit to backend/data/faqs.json to rebuild the index. Safe to
re-run (uses upsert, not add).

Usage (from backend/, with the venv active):
    python scripts/build_faq_index.py
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow running this script directly (python scripts/build_faq_index.py) by
# putting backend/ on sys.path, so `app.*` imports resolve the same way they
# do when the FastAPI app runs from backend/ as the working directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.embedding_service import embedding_service
from app.services.faq_index_service import faq_index_service


def main() -> None:
    embedding_service.load()
    print(f"Embedding model loaded. Dimension: {embedding_service.dimension}")

    indexed = faq_index_service.build()
    collection_count = faq_index_service.count()
    print(f"Encoded and upserted {indexed} FAQ records.")
    print(f"Collection count after build: {collection_count}")

    if collection_count != indexed:
        print(
            f"WARNING: collection count ({collection_count}) != records just "
            f"indexed ({indexed}). Investigate before continuing.",
            file=sys.stderr,
        )

    # Spot check: query the collection with FAQ-001's own question (encoded as
    # a *query*, via the query prefix) and confirm it retrieves itself with a
    # high similarity score. This is a self-consistency check, not the real
    # retrieval test (that's Task 8) - it just confirms the passage/query
    # encode paths and the ChromaDB round trip all agree with each other.
    collection = faq_index_service.get_collection()
    probe = collection.get(ids=["FAQ-001"], include=["documents"])
    probe_question = probe["documents"][0]
    probe_embedding = embedding_service.encode_queries([probe_question])

    result = collection.query(
        query_embeddings=probe_embedding.tolist(),
        n_results=3,
        include=["documents", "distances", "metadatas"],
    )

    print("\nSpot check - querying with FAQ-001's own question:")
    print(f"  Query text: {probe_question!r}")
    for rank, (rid, doc, dist) in enumerate(
        zip(result["ids"][0], result["documents"][0], result["distances"][0]), start=1
    ):
        # Chroma's "cosine" space returns distance = 1 - cosine_similarity.
        similarity = 1 - dist
        print(f"  #{rank} {rid} (similarity={similarity:.4f}): {doc!r}")


if __name__ == "__main__":
    main()
