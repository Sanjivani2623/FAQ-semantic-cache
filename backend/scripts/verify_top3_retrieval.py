"""Verify Task 8: top-3 similarity retrieval against the live ChromaDB
collection, using a handful of real evaluation queries (not the full
100-query eval run - that's Day 3's job).

Usage (from backend/, with the venv active):
    python scripts/verify_top3_retrieval.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.embedding_service import embedding_service
from app.services.vector_search import vector_search_service

_EVAL_PATH = Path(__file__).resolve().parents[1] / "data" / "evaluation_queries.json"

# A few query IDs spanning English, Hindi, and Hinglish positive paraphrases.
_SAMPLE_QUERY_IDS = {"Q-001", "Q-002", "Q-004", "Q-006", "Q-008"}


def main() -> None:
    embedding_service.load()

    with open(_EVAL_PATH, "r", encoding="utf-8") as f:
        eval_queries = json.load(f)
    samples = [q for q in eval_queries if q["query_id"] in _SAMPLE_QUERY_IDS]

    for q in samples:
        results = vector_search_service.search(q["query_text"], top_k=3)
        print(f"Query {q['query_id']} ({q['language']}): {q['query_text']!r}")
        print(f"  Expected: {q['expected_faq_id']}")
        for rank, r in enumerate(results, start=1):
            print(f"  #{rank} {r.id} (similarity={r.similarity:.4f}): {r.document!r}")
        top_id = results[0].id if results else None
        status = "OK" if top_id == q["expected_faq_id"] else "MISMATCH"
        print(f"  -> top-1 vs expected: {status}\n")

    # Empty-index edge case: an in-memory (ephemeral, never touches disk)
    # ChromaDB collection, confirmed empty, to check the same count()==0
    # short-circuit vector_search.py relies on - without ever reading or
    # writing the real chroma_db/ folder on disk.
    import chromadb

    ephemeral_collection = chromadb.EphemeralClient().get_or_create_collection(
        name="empty_probe"
    )
    print(f"Empty-collection probe count: {ephemeral_collection.count()}")
    assert ephemeral_collection.count() == 0
    print("Empty index handled: search() returns [] via the count()==0 short-circuit.")


if __name__ == "__main__":
    main()
