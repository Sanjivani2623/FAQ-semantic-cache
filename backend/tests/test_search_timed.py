"""Day 3 Task 1b: search_timed() reports embedding time and vector-store time
separately (CLAUDE.md: "Separate model loading, embedding, vector lookup, and
LLM generation time"). Uses the throwaway `isolated_faq_index`.
"""
from __future__ import annotations

import time

import pytest

from app.services.vector_search import TimedSearch, vector_search_service

QUERY = "How can I track my order?"


@pytest.fixture(autouse=True)
def _use_isolated_index(isolated_faq_index):
    yield


def test_search_timed_returns_same_results_as_search():
    plain = vector_search_service.search(QUERY, top_k=3)
    timed = vector_search_service.search_timed(QUERY, top_k=3)
    assert isinstance(timed, TimedSearch)
    assert [r.id for r in timed.results] == [r.id for r in plain]
    assert [r.similarity for r in timed.results] == pytest.approx(
        [r.similarity for r in plain]
    )


def test_timings_are_positive_floats_in_milliseconds():
    timed = vector_search_service.search_timed(QUERY, top_k=3)
    assert isinstance(timed.embed_ms, float) and timed.embed_ms > 0
    assert isinstance(timed.query_ms, float) and timed.query_ms > 0


def test_component_timings_fit_inside_wall_clock():
    # The two parts are measured inside the call, so their sum can never
    # exceed the externally measured time of the whole call.
    start = time.perf_counter()
    timed = vector_search_service.search_timed(QUERY, top_k=3)
    wall_ms = (time.perf_counter() - start) * 1000
    assert timed.embed_ms + timed.query_ms <= wall_ms


def test_source_filter_is_supported_and_empty_result_skips_embedding():
    faq_only = vector_search_service.search_timed(QUERY, top_k=3, source="faq")
    assert all(r.metadata["source"] == "faq" for r in faq_only.results)

    empty = vector_search_service.search_timed(QUERY, top_k=3, source="nope")
    assert empty.results == []
    # No candidates exist, so the query is never embedded: embed time is 0.0
    # (not a fabricated number), and the store check still took measurable time.
    assert empty.embed_ms == 0.0
    assert empty.query_ms >= 0.0


def test_search_delegates_to_search_timed(monkeypatch):
    sentinel = [object()]
    monkeypatch.setattr(
        vector_search_service,
        "search_timed",
        lambda query_text, top_k=3, source=None, include_expired=False: TimedSearch(
            results=sentinel, embed_ms=1.0, query_ms=2.0
        ),
    )
    assert vector_search_service.search(QUERY, top_k=3) is sentinel
