"""Day 3 Task 1a: the optional `source` filter on retrieval.

Evaluation must search ONLY the frozen FAQ corpus (source == "faq"), even when
runtime cache entries (source == "cache") exist in the same collection. These
tests use the throwaway `isolated_faq_index`, never the real data/chroma_db.
"""
from __future__ import annotations

import importlib

import pytest

from app.services import cache_service
from app.services.vector_search import vector_search_service

# Deliberately unrelated to every FAQ (support topics), so an exact-text query
# makes the inserted cache entry the unambiguous top-1 when unfiltered.
CACHE_QUESTION = "Do you sell gift cards for birthdays?"


@pytest.fixture(scope="module")
def index_with_cache_entry(isolated_faq_index):
    fis_module = importlib.import_module("app.services.faq_index_service")
    # Safety: refuse to insert into anything that looks like the real index.
    assert fis_module._CHROMA_DIR.name != "chroma_db"
    entry_id = cache_service.insert(
        question=CACHE_QUESTION,
        answer="Test-only answer.",
        category="generated",
        language="en",
    )
    yield entry_id


def test_unfiltered_search_still_sees_cache_entries(index_with_cache_entry):
    results = vector_search_service.search(CACHE_QUESTION, top_k=3)
    assert results[0].id == index_with_cache_entry
    assert results[0].metadata["source"] == "cache"


def test_source_faq_returns_only_faq_entries(index_with_cache_entry):
    results = vector_search_service.search(CACHE_QUESTION, top_k=3, source="faq")
    assert len(results) == 3
    assert all(r.metadata["source"] == "faq" for r in results)
    assert not any(r.id.startswith("CACHE-") for r in results)


def test_source_cache_returns_only_cache_entries(index_with_cache_entry):
    results = vector_search_service.search(CACHE_QUESTION, top_k=3, source="cache")
    # Only one cache entry exists, so fewer than top_k results is correct.
    assert [r.id for r in results] == [index_with_cache_entry]


def test_source_with_no_matching_entries_returns_empty_list(index_with_cache_entry):
    assert vector_search_service.search(CACHE_QUESTION, top_k=3, source="nope") == []


def test_evaluate_default_can_hit_a_cache_entry(index_with_cache_entry):
    decision = cache_service.evaluate(CACHE_QUESTION)
    assert decision.is_hit
    assert decision.match.id == index_with_cache_entry


def test_evaluate_source_faq_never_considers_cache_entries(index_with_cache_entry):
    decision = cache_service.evaluate(CACHE_QUESTION, source="faq")
    assert decision.candidates, "expected FAQ candidates"
    assert all(c.metadata["source"] == "faq" for c in decision.candidates)
    assert decision.match is None or decision.match.metadata["source"] == "faq"


def test_lookup_passes_source_through(index_with_cache_entry):
    result = cache_service.lookup(CACHE_QUESTION, source="faq")
    assert all(c.metadata["source"] == "faq" for c in result.decision.candidates)
