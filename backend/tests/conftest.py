"""Shared pytest fixtures for backend tests.

Inserts backend/ onto sys.path (same fix used in scripts/) so `from app.*
import ...` works when pytest's rootdir is backend/tests.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from app.core.config import settings
from app.services.embedding_service import embedding_service


@pytest.fixture(autouse=True)
def _isolate_request_log(tmp_path, monkeypatch):
    """Safety net: point the SQLite request log at a per-test temp file for
    EVERY test, so no test that goes through /chat can ever write rows into
    the real backend/data/request_log.db. Tests that care about the log's
    contents override request_log_db_path themselves (their own fixtures run
    after this one and win).
    """
    monkeypatch.setattr(
        settings, "request_log_db_path", str(tmp_path / "isolated_request_log.db")
    )


@pytest.fixture(scope="session", autouse=True)
def _load_embedding_model():
    """Load the embedding model once per test session.

    embedding_service is a singleton and load() is a no-op after the first
    call, but doing it explicitly here (session-scoped, autouse) means the
    multi-second model load happens once up front rather than silently on
    whichever test happens to run first.
    """
    embedding_service.load()


@pytest.fixture(scope="module")
def isolated_faq_index(tmp_path_factory):
    """A throwaway ChromaDB index (the 30 real FAQs, built fresh) in a temp
    directory, swapped in for the dev index for the duration of one test
    module.

    Why: tests of the cache management endpoints must insert, delete and
    CLEAR entries. Clear removes every generated entry, so running it against
    backend/data/chroma_db would wipe the developer's real runtime cache.

    How: every cache operation reaches ChromaDB through
    faq_index_service.get_collection() (verified: cache_service x5,
    vector_search x1), and that singleton resolves its directory from the
    module-level _CHROMA_DIR at client-creation time. So rebinding _CHROMA_DIR
    and clearing the cached client/collection redirects everything with no
    app-code change. The original references are restored on teardown, so
    modules that read the real index (test_cache_service_core) are unaffected
    regardless of test order.
    """
    import importlib

    # import_module always returns the MODULE (a `from app.services import
    # faq_index_service` could return the singleton if the package ever
    # re-exports that name).
    fis_module = importlib.import_module("app.services.faq_index_service")

    service = fis_module.faq_index_service
    saved = (fis_module._CHROMA_DIR, service._client, service._collection)
    fis_module._CHROMA_DIR = tmp_path_factory.mktemp("isolated_chroma")
    service._client = None
    service._collection = None
    try:
        service.build()
        yield service
    finally:
        fis_module._CHROMA_DIR, service._client, service._collection = saved
