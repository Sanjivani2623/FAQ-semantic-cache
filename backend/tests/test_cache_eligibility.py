"""Task 5: unit tests for cache_eligibility.check_eligibility().

Pure-function tests: no embedding model, ChromaDB, or Gemini needed.
"""
from __future__ import annotations

import pytest

from app.services.cache_eligibility import check_eligibility, detect_language

GOOD_ANSWER = (
    "You can usually return eligible items within the return window shown "
    "on the order page. Refunds are processed to the original payment method."
)


def _check(query, answer=GOOD_ANSWER, near_miss=False, error=None):
    return check_eligibility(
        query, answer, used_near_miss_context=near_miss, error=error
    )


def test_generic_question_and_answer_is_eligible():
    decision = _check("How do returns work for packaged goods?")
    assert decision.eligible
    assert decision.reason is None


def test_my_order_phrasing_alone_is_not_a_trigger():
    assert _check("Can I cancel my order before it ships?").eligible


def test_llm_error_is_ineligible():
    decision = _check("How do returns work?", answer=None, error="ServerError: boom")
    assert (decision.eligible, decision.reason) == (False, "llm_error")


def test_empty_answer_is_ineligible():
    decision = _check("How do returns work?", answer="   ")
    assert decision.reason == "empty_answer"


def test_near_miss_context_answer_is_ineligible():
    decision = _check("How do returns work?", near_miss=True)
    assert decision.reason == "near_miss_context"


@pytest.mark.parametrize(
    "query, reason",
    [
        ("Please email me at asha.k@example.com about my refund", "query_pii:email"),
        ("Call me on 9876543210 about delivery", "query_pii:phone_number"),
        ("My number is +91 98765 43210", "query_pii:phone_number"),
        ("Charged on card 4111 1111 1111 1111 twice", "query_pii:card_number"),
        ("I paid via asha@okhdfc and it failed", "query_pii:upi_id"),
        ("The OTP never arrived, what now?", "query_pii:otp_or_cvv"),
        ("Where is order #48213?", "query_specific:order_id"),
        # 7 digits trips the PII long-digit-run check first (checked before
        # order-ID patterns) - blocked either way, only the reason code differs.
        ("Status of order OD1234567 please", "query_pii:long_digit_run"),
        ("Status of order OD12AB please", "query_specific:order_id"),
        ("I was charged Rs. 450 twice", "query_specific:amount"),
        ("I was charged ₹450 twice", "query_specific:amount"),
        ("My order was supposed to come yesterday", "query_specific:date_or_time"),
        ("Delivery was promised by 5 pm", "query_specific:date_or_time"),
        ("Order placed on 12 Dec never arrived", "query_specific:date_or_time"),
        ("मेरा ऑर्डर कल आना था", "query_specific:date_or_time"),
    ],
)
def test_query_side_blocks(query, reason):
    assert _check(query).reason == reason


@pytest.mark.parametrize(
    "answer",
    [
        "Sorry, I don't have that information right now.",
        "That is outside what I can help with in this chat.",
        "I'm not sure about that, please contact support for details.",
        "Mujhe pata nahi, kripya support se sampark karein aur poochh lein.",
        "मुझे इसकी जानकारी पता नहीं है, कृपया सहायता से संपर्क करें।",
    ],
)
def test_uncertain_or_decline_answers_are_ineligible(answer):
    assert _check("How do returns work?", answer=answer).reason == "answer_uncertain"


def test_answer_echoing_pii_is_ineligible():
    decision = _check(
        "How do refunds work?",
        answer="Your refund will be sent to the account linked with 9876543210 soon.",
    )
    assert decision.reason == "answer_pii:phone_number"


def test_answer_length_bounds():
    assert _check("How do returns work?", answer="Yes, you can.").reason == "answer_length"
    assert _check("How do returns work?", answer="x" * 900).reason == "answer_length"


def test_pincode_question_is_not_flagged_as_pin_secret():
    # "pin code" is a normal delivery topic; only OTP/CVV/CVC are blocked.
    assert _check("Do you deliver to my pin code?").eligible


def test_detect_language():
    assert detect_language("मेरा ऑर्डर कहां है") == "hi"
    assert detect_language("Where is my order") == "en"
    assert detect_language("Mera order kahan hai") == "en"  # romanized Hinglish
