"""Shared pytest fixtures for backend tests.

Inserts backend/ onto sys.path (same fix used in scripts/) so `from app.*
import ...` works when pytest's rootdir is backend/tests.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from app.services.embedding_service import embedding_service


@pytest.fixture(scope="session", autouse=True)
def _load_embedding_model():
    """Load the embedding model once per test session.

    embedding_service is a singleton and load() is a no-op after the first
    call, but doing it explicitly here (session-scoped, autouse) means the
    multi-second model load happens once up front rather than silently on
    whichever test happens to run first.
    """
    embedding_service.load()
