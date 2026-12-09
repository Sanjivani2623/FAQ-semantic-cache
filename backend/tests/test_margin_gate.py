"""Day 3 Step 4(b): top-1 vs top-2 minimum-margin gate in decide_hit().

A candidate that clears the similarity threshold is still treated as a miss
(-> Gemini) when its lead over the best *competing FAQ* is smaller than
`min_margin`. Pure-function tests with hand-built SearchResult objects: no
embedding model, no ChromaDB. The real-data effect is measured separately
by the benchmark (see PROJECT_PLAN.md decision log).
"""
from __future__ import annotations

from app.services.cache_service import decide_hit
from app.services.vector_search import SearchResult


def _faq(fid: str, sim: float, doc: str = "some faq question") -> SearchResult:
    return SearchResult(id=fid, similarity=sim, document=doc, metadata={"source": "faq"})


def _gen(gid: str, sim: float) -> SearchResult:
    return SearchResult(
        id=gid, similarity=sim, document="generated question", metadata={"source": "cache"}
    )


Q = "How do I get my money back?"


def test_default_margin_is_disabled():
    # Existing callers (no min_margin argument) keep the old behaviour.
    d = decide_hit(Q, [_faq("FAQ-001", 0.90), _faq("FAQ-002", 0.899)], threshold=0.87)
    assert d.is_hit and not d.margin_blocked


def test_narrow_lead_over_runner_up_is_blocked():
    d = decide_hit(Q, [_faq("FAQ-018", 0.8922), _faq("FAQ-017", 0.8870)],
                   threshold=0.87, min_margin=0.010)
    assert not d.is_hit
    assert d.match is None
    assert d.margin_blocked
    assert not d.negation_blocked


def test_clear_lead_over_runner_up_is_a_hit():
    d = decide_hit(Q, [_faq("FAQ-001", 0.93), _faq("FAQ-002", 0.85)],
                   threshold=0.87, min_margin=0.010)
    assert d.is_hit and not d.margin_blocked


def test_margin_boundary_is_inclusive():
    # lead of exactly min_margin is enough (blocked only when strictly smaller).
    d = decide_hit(Q, [_faq("FAQ-001", 0.90), _faq("FAQ-002", 0.875)],
                   threshold=0.87, min_margin=0.025)
    assert d.is_hit


def test_below_threshold_is_a_plain_miss_not_margin_blocked():
    d = decide_hit(Q, [_faq("FAQ-001", 0.80), _faq("FAQ-002", 0.799)],
                   threshold=0.87, min_margin=0.010)
    assert not d.is_hit and not d.margin_blocked


def test_single_candidate_has_no_margin_to_check():
    d = decide_hit(Q, [_faq("FAQ-001", 0.90)], threshold=0.87, min_margin=0.010)
    assert d.is_hit and not d.margin_blocked


def test_generated_entries_neither_compete_nor_get_gated():
    # Runtime cache entries are near-duplicates of FAQs by construction, so a
    # generated runner-up must not count as an ambiguous competitor...
    d = decide_hit(Q, [_faq("FAQ-001", 0.90), _gen("gen-1", 0.899), _faq("FAQ-002", 0.80)],
                   threshold=0.87, min_margin=0.010)
    assert d.is_hit and not d.margin_blocked
    # ...and a generated entry as the top hit is not margin-gated at all.
    d2 = decide_hit(Q, [_gen("gen-1", 0.95), _faq("FAQ-001", 0.949)],
                    threshold=0.87, min_margin=0.010)
    assert d2.is_hit and not d2.margin_blocked


def test_negation_veto_takes_precedence_over_margin():
    faq = SearchResult(id="FAQ-006", similarity=0.93,
                       document="Can I cancel my order after placing it?",
                       metadata={"source": "faq"})
    d = decide_hit("I cannot cancel my order.", [faq, _faq("FAQ-008", 0.929)],
                   threshold=0.87, min_margin=0.010)
    assert not d.is_hit
    assert d.negation_blocked and not d.margin_blocked


def test_pure_same_inputs_same_output():
    cands = [_faq("FAQ-018", 0.8922), _faq("FAQ-017", 0.8870)]
    a = decide_hit(Q, cands, threshold=0.87, min_margin=0.010)
    b = decide_hit(Q, cands, threshold=0.87, min_margin=0.010)
    assert a == b
