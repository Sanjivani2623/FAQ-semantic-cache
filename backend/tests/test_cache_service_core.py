"""Task 12: repeatable regression tests over cache_service.evaluate() - the
real embedding model + ChromaDB-backed FAQ index, exactly as the app uses
them.

Scope, deliberately: only paraphrase/negative/unrelated behavior CONFIRMED
STABLE by scripts/run_eval_diagnostic.py's full 100-query run (see
HANDOFF.md's Task 12 findings). Known-shaky cases - threshold misses close
to 0.87, Hindi/Hinglish wrong-top-candidate retrieval, and the documented
hard-negative false positives - are deliberately NOT asserted here: those
are exactly what Day 3's five-threshold benchmark exists to quantify, and
asserting on them now would make this suite flap every time the threshold
changes instead of actually catching a real regression.
"""
from __future__ import annotations

from app.services.cache_service import evaluate


# --- Positive paraphrases: confirmed-correct hits from the real eval set ---

def test_positive_english_tracking():
    d = evaluate("Where can I see my order's live location?")  # Q-001
    assert d.is_hit
    assert d.match.id == "FAQ-001"


def test_positive_hindi_tracking():
    d = evaluate("मैं अपने ऑर्डर को ट्रैक कैसे करूं?")  # Q-002
    assert d.is_hit
    assert d.match.id == "FAQ-001"


def test_positive_english_cancellation():
    d = evaluate("Is it possible to cancel my order right after I place it?")  # Q-011
    assert d.is_hit
    assert d.match.id == "FAQ-006"


def test_margin_gate_trade_off_q041_is_now_a_deliberate_miss():
    # Day 3 Step 4(b): Q-041 was a correct FAQ-021 hit (0.8935) but leads
    # FAQ-025 by only 0.0087 (< min_top_margin 0.010), so it now falls through
    # to the LLM. This is one of the 4 correct hits the approved margin gate
    # trades away; retrieval still ranks the right FAQ first.
    d = evaluate("What are all the ways I can pay for my order?")  # Q-041
    assert not d.is_hit
    assert d.margin_blocked
    assert d.candidates[0].id == "FAQ-021"


def test_positive_english_delivery_instructions():
    d = evaluate("Can I ask the delivery person to leave my order at the door?")  # Q-059
    assert d.is_hit
    assert d.match.id == "FAQ-030"


# --- Negation guard, exercised through the full evaluate() pipeline ---
# (unit-level coverage of the guard's own matching logic is in
# test_negation_guard.py; these confirm it's correctly wired in here.)

def test_plan_example_cancel_question_still_hits():
    d = evaluate("Can I cancel my order?")
    assert d.is_hit
    assert d.match.id == "FAQ-006"


def test_plan_example_negated_cancel_is_blocked():
    d = evaluate("I cannot cancel my order.")
    assert not d.is_hit
    assert d.negation_blocked


def test_margin_gate_trade_off_plan_example_return_is_now_a_deliberate_miss():
    # Day 3 Step 4(b): the plan's own generic example is ambiguous between
    # FAQ-012 (0.8921) and FAQ-006 (0.8902) - a 0.0019 lead, below
    # min_top_margin 0.010 - so it now falls through to the LLM instead of
    # being served FAQ-012 (non-perishable returns), which is arguably the
    # wrong answer for a generic return question. Out-of-sample trade-off
    # recorded in PROJECT_PLAN.md's decision log.
    d = evaluate("Can I return my order?")
    assert not d.is_hit
    assert d.margin_blocked


def test_eval_set_negated_cancel_is_blocked():
    d = evaluate("I cannot cancel my order.")  # Q-061
    assert not d.is_hit
    assert d.negation_blocked


# --- Negatives: unrelated / contradictory-intent, confirmed-correct misses ---

def test_unrelated_weather_question_misses():
    d = evaluate("What's the weather like today?")  # Q-086
    assert not d.is_hit


def test_unrelated_capital_of_france_misses():
    d = evaluate("What is the capital of France?")  # Q-089
    assert not d.is_hit


def test_negative_refund_never_arrived_misses():
    d = evaluate("My refund never arrived even after a week.")  # Q-064
    assert not d.is_hit
