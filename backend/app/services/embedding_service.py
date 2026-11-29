"""Embedding service: loads the multilingual Sentence Transformer model once and
turns text into normalized embeddings.

Normalizing to unit length means the inner (dot) product between two embeddings
equals their cosine similarity - this is what lets ChromaDB's cosine-similarity
search give us a direct 0..1 similarity score we can threshold against.
"""
from __future__ import annotations

import threading

import numpy as np
from sentence_transformers import SentenceTransformer

from app.core.config import settings


class EmbeddingService:
    """Thread-safe singleton wrapper around the Sentence Transformer model.

    The model (~470 MB) is loaded once and reused for every request - reloading
    it per-request would add seconds of latency to every single call.
    """

    _instance: "EmbeddingService | None" = None
    _lock = threading.Lock()

    def __new__(cls) -> "EmbeddingService":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    instance = super().__new__(cls)
                    instance._model = None
                    cls._instance = instance
        return cls._instance

    def load(self) -> None:
        """Load the model into memory. Safe to call repeatedly (no-op after the first time)."""
        if self._model is None:
            self._model = SentenceTransformer(settings.embedding_model_name)

    @property
    def dimension(self) -> int:
        self.load()
        return self._model.get_sentence_embedding_dimension()

    def encode(self, texts: list[str]) -> np.ndarray:
        """Encode a list of texts into L2-normalized embeddings (unit length)."""
        self.load()
        embeddings = self._model.encode(
            texts, convert_to_numpy=True, show_progress_bar=False
        )
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms[norms == 0] = 1e-12  # guard a theoretical zero vector
        return embeddings / norms


# Module-level singleton, imported wherever embeddings are needed.
embedding_service = EmbeddingService()
