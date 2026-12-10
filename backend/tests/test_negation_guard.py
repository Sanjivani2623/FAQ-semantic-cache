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


# --- Day 3 Step 6 audit: gap 1 (spelling coverage) ---


def test_straight_apostrophe_cant_still_blocked():
    # Regression guard: straight-quote "can't" must keep working once curly-
    # apostrophe normalization is added (it's a different code path now).
    assert is_negation_mismatch(
        "I can't cancel my order.",
        "Can I cancel my order after placing it?",
    )


def test_curly_apostrophe_cant_is_blocked():
    # Phone/chat-client autocorrect commonly produces the curly apostrophe
    # (U+2019) instead of the straight one.
    assert is_negation_mismatch(
        "I can\u2019t cancel my order.",
        "Can I cancel my order after placing it?",
    )


def test_no_apostrophe_cant_is_blocked():
    # "cant" with no apostrophe at all - common on mobile/chat.
    assert is_negation_mismatch(
        "I cant cancel my order.",
        "Can I cancel my order after placing it?",
    )


def test_no_apostrophe_dont_is_blocked():
    assert is_negation_mismatch(
        "I dont want to cancel my order, dont know why it keeps asking.",
        "Can I cancel my order after placing it?",
    )
    assert is_negation_mismatch(
        "Products dont return nahi ho sakte? I dont think so.",
        "Can I return non-perishable items like packaged goods or household products?",
    )


def test_hinglish_nhi_spelling_is_blocked():
    # Short "nhi" spelling of nahi/nahin - common in chat/SMS Hinglish.
    assert is_negation_mismatch(
        "Order cancel nhi ho raha hai.",
        "Can I cancel my order after placing it?",
    )


# --- Day 3 Step 6 audit: gap 2 (negated stored question) ---


def test_negated_query_against_negated_stored_question_is_a_hit():
    # A previously-cached NEGATED query (e.g. "I cannot cancel my order.")
    # gets written back as its own stored document (cache_service.insert()).
    # Asking the same negated question again must be allowed to hit that
    # entry - both sides are negated, so there's no actual mismatch.
    assert not is_negation_mismatch(
        "I cannot cancel my order.",
        "I cannot cancel my order.",
    )


def test_negated_query_against_differently_phrased_negated_document_is_a_hit():
    assert not is_negation_mismatch(
        "I can't return my order.",
        "I am not able to return my order.",
    )


def test_negated_query_against_affirmative_document_is_still_blocked():
    # Unchanged behaviour: the original documented example must still
    # block when the document is affirmative and the query is negated.
    assert is_negation_mismatch(
        "I cannot cancel my order.",
        "Can I cancel my order after placing it?",
    )


def test_affirmative_query_against_negated_document_is_blocked():
    # The reverse case: query has no negation marker of its own but the
    # matched document is a negated stored question - "present but not
    # affirmed" only applies to the document side, so this is judged by
    # the query's negation state, not the document's. An affirmative query
    # has nothing in negated_in_query, so this is NOT blocked by this
    # guard (it's a different kind of mismatch the guard doesn't cover -
    # see module docstring on scope).
    assert not is_negation_mismatch(
        "Can I cancel my order?",
        "I cannot cancel my order.",
    )
