"""Day 3 Step 6, gaps 3 and 4.

Gap 3: faq_index_service.build() must drop FAQ IDs that were removed from
faqs.json (and must never touch runtime cache entries).
Gap 4: expired runtime entries must not take search slots, and live generated
entries must not hide the runner-up FAQ from the margin gate.

Every test runs against a throwaway ChromaDB directory - never the real index.
"""
from __future__ import annotations

import importlib
import json

import pytest

from app.services import cache_service
from app.services.vector_search import SearchResult, vector_search_service

_RETURN_Q = "Can I return my order?"


@pytest.fixture()
def fresh_index(tmp_path):
    """Function-scoped temp index with the real 30 FAQs built fresh."""
    fis_module = importlib.import_module("app.services.faq_index_service")
    service = fis_module.faq_index_service
    saved = (
        fis_module._CHROMA_DIR,
        fis_module._FAQS_PATH,
        service._client,
        service._collection,
    )
    fis_module._CHROMA_DIR = tmp_path / "chroma"
    service._client = None
    service._collection = None
    try:
        service.build()
        yield fis_module, service
    finally:
        (
            fis_module._CHROMA_DIR,
            fis_module._FAQS_PATH,
            service._client,
            service._collection,
        ) = saved


def _faq_ids(service) -> set[str]:
    return set(service.get_collection().get(where={"source": "faq"}, include=[])["ids"])


def test_build_removes_faqs_deleted_from_file(fresh_index, tmp_path):
    fis_module, service = fresh_index
    faqs = json.loads(fis_module._FAQS_PATH.read_text(encoding="utf-8"))
    assert len(_faq_ids(service)) == len(faqs)

    removed_id = faqs[-1]["faq_id"]
    smaller = tmp_path / "faqs_smaller.json"
    smaller.write_text(json.dumps(faqs[:-1]), encoding="utf-8")
    fis_module._FAQS_PATH = smaller

    assert service.build() == len(faqs) - 1
    ids = _faq_ids(service)
    assert len(ids) == len(faqs) - 1
    assert removed_id not in ids


def test_build_keeps_runtime_cache_entries(fresh_index, tmp_path):
    fis_module, service = fresh_index
    entry_id = cache_service.insert("Where is my parcel?", "ans", "generated", "en")
    faqs = json.loads(fis_module._FAQS_PATH.read_text(encoding="utf-8"))
    smaller = tmp_path / "faqs_smaller.json"
    smaller.write_text(json.dumps(faqs[:-1]), encoding="utf-8")
    fis_module._FAQS_PATH = smaller

    service.build()
    assert service.get_collection().get(ids=[entry_id])["ids"] == [entry_id]


def test_search_skips_expired_entries(fresh_index):
    expired = {
        cache_service.insert(_RETURN_Q, "old", "generated", "en", ttl_seconds=-100)
        for _ in range(9)
    }
    results = vector_search_service.search(_RETURN_Q, top_k=3)
    assert len(results) == 3
    assert not expired & {r.id for r in results}

    everything = vector_search_service.search(
        _RETURN_Q, top_k=9, include_expired=True
    )
    assert expired & {r.id for r in everything}


def test_search_source_cache_with_only_expired_entries_is_empty(fresh_index):
    cache_service.insert(_RETURN_Q, "old", "generated", "en", ttl_seconds=-100)
    assert vector_search_service.search(_RETURN_Q, source="cache") == []


def test_expired_duplicates_do_not_flip_margin_miss_into_hit(fresh_index):
    baseline = cache_service.evaluate(_RETURN_Q)
    for _ in range(9):
        cache_service.insert(_RETURN_Q, "old", "generated", "en", ttl_seconds=-100)
    after = cache_service.evaluate(_RETURN_Q)

    assert after.is_hit == baseline.is_hit
    assert after.margin_blocked == baseline.margin_blocked
    assert [c.id for c in after.candidates] == [c.id for c in baseline.candidates]


def _sr(id_: str, sim: float, source: str) -> SearchResult:
    return SearchResult(id=id_, similarity=sim, document="x", metadata={"source": source})


def test_live_generated_entries_do_not_hide_runner_up_faq(monkeypatch):
    live = [
        _sr("FAQ-A", 0.900, "faq"),
        _sr("CACHE-1", 0.899, "cache"),
        _sr("CACHE-2", 0.898, "cache"),
        _sr("CACHE-3", 0.897, "cache"),
        _sr("FAQ-B", 0.896, "faq"),  # runner-up FAQ sits outside the top 3
    ]
    monkeypatch.setattr(
        vector_search_service, "search", lambda *a, **k: list(live)
    )
    decision = cache_service.evaluate("whatever", top_k=3, threshold=0.87)

    assert decision.margin_blocked is True
    assert decision.is_hit is False
    assert len(decision.candidates) == 3  # returned list is still trimmed to top_k
