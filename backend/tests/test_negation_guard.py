"""Task 11/12: unit tests for the negation guard's own matching logic.

These run directly against negation_guard.is_negation_mismatch() with
hand-written query/document pairs - no embedding model or ChromaDB needed,
so they're fast and deterministic. Integration coverage (that the guard is
correctly wired into cache_service.evaluate() against the real model) is
in test_cache_service_core.py.
"""
from __future__ import annotations

from app.services.negation_guard import is_negation_mismatch


def test_plain_cancel_question_not_blocked():
    assert not is_negation_mismatch(
        "Can I cancel my order?",
        "Can I cancel my order after placing it?",
    )


def test_negated_cancel_is_blocked():
    assert is_negation_mismatch(
        "I cannot cancel my order.",
        "Can I cancel my order after placing it?",
    )


def test_negated_return_is_blocked():
    assert is_negation_mismatch(
        "I cannot return my order.",
        "Can I return non-perishable items like packaged goods or household products?",
    )


def test_hindi_negated_cancel_is_blocked():
    assert is_negation_mismatch(
        "मैं अपना ऑर्डर कैंसिल नहीं कर पा रहा हूं।",
        "What is the cancellation window?",
    )


def test_hinglish_negated_return_is_blocked():
    assert is_negation_mismatch(
        "Kaunse products return nahi ho sakte delivery ke baad?",
        "Can I return non-perishable items like packaged goods or household products?",
    )


def test_negation_far_from_intent_keyword_does_not_cross_contaminate():
    # "not" is 10 tokens away from "cancel" (_WINDOW=5) - a different
    # clause entirely. Must NOT be flagged, or the guard would veto almost
    # any sentence containing both a negation word and "cancel" anywhere.
    assert not is_negation_mismatch(
        "I was not happy with the delivery speed yesterday, anyway, can I cancel my order?",
        "Can I cancel my order after placing it?",
    )


def test_out_of_scope_intent_is_never_blocked():
    # "track" isn't a covered intent (only cancel/return are) - must never
    # be flagged, regardless of negation words present.
    assert not is_negation_mismatch(
        "I am not able to track my order at all.",
        "My order tracking isn't updating. What should I do?",
    )


def test_no_negation_marker_at_all_is_never_blocked():
    assert not is_negation_mismatch(
        "What is the cancellation window?",
        "What is the cancellation window?",
    )
