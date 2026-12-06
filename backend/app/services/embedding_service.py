"""Embedding service: loads the multilingual embedding model once and turns FAQ
text and user queries into normalized embeddings.

The configured model (intfloat/multilingual-e5-small) is a *retrieval*-trained
model, not a general similarity/STS model like the plan's original MiniLM
choice. It expects a different text prefix depending on which side of a search
you're encoding:
  - "passage: " for the documents being searched (our FAQ canonical questions)
  - "query: "   for the text doing the searching (the user's incoming question)
Using the wrong prefix (or no prefix) measurably hurts retrieval quality for
this model family - this distinction is why there are two public methods
below instead of one generic encode(). See PROJECT_PLAN.md's decision log
(Day 1) for the diagnostic that led to choosing this model.
"""
from __future__ import annotations

import threading

import numpy as np
from sentence_transformers import SentenceTransformer

from app.core.config import settings

_QUERY_PREFIX = "query: "
_PASSAGE_PREFIX = "passage: "


class EmbeddingService:
    """Thread-safe singleton wrapper around the Sentence Transformer model.

    The model is loaded once and reused for every request - reloading it
    per-request would add seconds of latency to every single call.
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
        return self._model.get_embedding_dimension()

    def _encode(self, texts: list[str], prefix: str) -> np.ndarray:
        self.load()
        prefixed = [f"{prefix}{t}" for t in texts]
        embeddings = self._model.encode(
            prefixed, convert_to_numpy=True, show_progress_bar=False
        )
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms[norms == 0] = 1e-12  # guard a theoretical zero vector
        return embeddings / norms

    def encode_passages(self, texts: list[str]) -> np.ndarray:
        """Encode FAQ/document text - the side being searched over.

        Use this for FAQ canonical questions and anything else being stored
        in the ChromaDB collection.
        """
        return self._encode(texts, _PASSAGE_PREFIX)

    def encode_queries(self, texts: list[str]) -> np.ndarray:
        """Encode user-facing search queries - the side doing the searching.

        Use this for incoming user questions at retrieval time.
        """
        return self._encode(texts, _QUERY_PREFIX)


# Module-level singleton, imported wherever embeddings are needed.
embedding_service = EmbeddingService()
