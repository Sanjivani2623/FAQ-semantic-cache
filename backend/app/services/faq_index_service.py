"""FAQ index service: loads the FAQ corpus, encodes it, and persists it in a
ChromaDB collection.

This folds together Day 1 Task 6 (generate + normalize FAQ embeddings) and
Task 7 (build the ChromaDB collection). There is no separate "save raw
embeddings" step: ChromaDB's persistent client already stores vectors and
metadata together on disk, so the only thing worth persisting separately is
the embedding *computation* (the encode_passages() call), not its output.

FAQ canonical questions are the *documents being searched over*, so they are
always encoded with embedding_service.encode_passages() - never
encode_queries(). Getting this backwards would silently degrade retrieval
quality for this embedding model (see embedding_service.py / PROJECT_PLAN.md
decision log).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.services.embedding_service import embedding_service

# backend/app/services/faq_index_service.py -> parents[2] == backend/
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_FAQS_PATH = _BACKEND_DIR / "data" / "faqs.json"
_CHROMA_DIR = _BACKEND_DIR / "data" / "chroma_db"
_COLLECTION_NAME = "faqs"


class FAQIndexService:
    """Thread-safe singleton wrapper around the FAQ ChromaDB collection."""

    _instance: "FAQIndexService | None" = None
    _lock = threading.Lock()

    def __new__(cls) -> "FAQIndexService":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    instance = super().__new__(cls)
                    instance._client = None
                    instance._collection = None
                    cls._instance = instance
        return cls._instance

    def _get_client(self) -> chromadb.ClientAPI:
        if self._client is None:
            _CHROMA_DIR.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=str(_CHROMA_DIR),
                settings=ChromaSettings(anonymized_telemetry=False),
            )
        return self._client

    def get_collection(self):
        """Return the FAQ collection, creating it (empty) if it doesn't exist yet.

        hnsw:space is set to "cosine" so that, combined with the normalized
        embeddings embedding_service already produces, similarity scores map
        directly to cosine similarity - this is the project plan's explicit
        requirement, not an arbitrary choice.
        """
        if self._collection is None:
            client = self._get_client()
            self._collection = client.get_or_create_collection(
                name=_COLLECTION_NAME,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collection

    @staticmethod
    def _load_faqs() -> list[dict]:
        with open(_FAQS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)

    def build(self) -> int:
        """Encode every FAQ's canonical_question and upsert it into ChromaDB.

        Upsert (not add) so re-running this after an edit to faqs.json
        updates existing records instead of erroring on duplicate IDs.
        Uses faq_id as the ChromaDB document ID directly, per the plan's
        "stable record IDs as document IDs" requirement - no separate
        row-position mapping to maintain.

        Returns the number of FAQ records indexed.
        """
        faqs = self._load_faqs()
        ids = [f["faq_id"] for f in faqs]
        questions = [f["canonical_question"] for f in faqs]
        embeddings = embedding_service.encode_passages(questions)

        metadatas = [
            {
                "category": f["category"],
                "answer": f["answer"],
                "language": f["language"],
                "cache_eligible": f["cache_eligible"],
                # Tags this as part of the frozen FAQ corpus (vs. a runtime
                # cache entry inserted later) - lets cache_service.clear()
                # protect the FAQ corpus by default. FAQs never expire, so
                # deliberately no "expires_at" key here (see cache_service.py).
                "source": "faq",
            }
            for f in faqs
        ]

        collection = self.get_collection()
        collection.upsert(
            ids=ids,
            embeddings=embeddings.tolist(),
            documents=questions,
            metadatas=metadatas,
        )

        # Retire FAQs that were removed from faqs.json: delete source=="faq"
        # records whose ID is no longer in the file. Runtime cache entries
        # (source=="cache") are never touched.
        current_ids = set(ids)
        stale_ids = [
            existing_id
            for existing_id in collection.get(where={"source": "faq"}, include=[])["ids"]
            if existing_id not in current_ids
        ]
        if stale_ids:
            collection.delete(ids=stale_ids)
        return len(ids)

    def count(self) -> int:
        return self.get_collection().count()


# Module-level singleton, imported wherever the FAQ index is needed.
faq_index_service = FAQIndexService()
