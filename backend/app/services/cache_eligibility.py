"""Task 5: decides whether a freshly generated Gemini answer may be stored
in the semantic cache.

Policy (approved by the user): DEFAULT-DENY. An answer is stored only if it
passes every check below; anything else is simply not inserted. Stored
entries become future cache hits served without human review, so being too
conservative is the safe error.

Checks, in order (first failure wins, and its reason code is returned):
  1. Outcome: Gemini succeeded with a non-empty answer, and the answer was
     NOT shaped by near-miss context (those replies are deliberately hedged
     around one specific FAQ and are not reusable for other phrasings).
  2. Query side (the stored cache key is the raw user query): PII, payment
     data, order-ID-like tokens, amounts, and explicit dates/times.
  3. Answer side: PII patterns (in case Gemini echoed something back),
     uncertainty/decline markers, and a sanity length bound.

KNOWN LIMITATIONS (deliberately modest, like negation_guard.py - this is a
heuristic safeguard, not a complete privacy or uncertainty detector):
  - All checks are regex/keyword based. The uncertainty markers are mostly
    English with a few Hindi/Hinglish phrases; a decline worded differently
    in Hindi/Hinglish can slip through.
  - Personal names are NOT detected (no NER); only structured identifiers are.
  - Phrases like "my order" are intentionally NOT treated as personal: nearly
    every legitimate FAQ question uses them.
  - Some safe entries will be rejected (e.g. "today", "sorry", "outside" in
    an otherwise reusable answer). That is the intended error direction.
  - A stored generated answer can still later be served as a false-positive
    hit, exactly like an FAQ entry. Entries are tagged source="cache" so
    evaluation can report FAQ hits and generated hits separately.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class EligibilityDecision:
    eligible: bool
    reason: str | None = None
    """None when eligible; otherwise a short machine-readable reason code."""


# ---------------------------------------------------------------- patterns

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_UPI = re.compile(r"(?<![\w.])[\w.-]{2,}@[A-Za-z]{2,}\b")
_OTP_CVV = re.compile(r"\b(?:otp|cvv|cvc)\b", re.IGNORECASE)
_HASH_ID = re.compile(r"#\s?[A-Za-z0-9-]*\d[A-Za-z0-9-]*")
_ORDER_ID = re.compile(
    r"\border\s*(?:id|no\.?|number)?\s*[:#-]?\s*[A-Za-z]*\d{3,}", re.IGNORECASE
)
# A token with both letters and digits, 6+ chars (e.g. "OD1234567").
_ALNUM_ID = re.compile(
    r"\b(?=[A-Za-z0-9-]*[A-Za-z])(?=[A-Za-z0-9-]*\d)[A-Za-z0-9-]{6,}\b"
)
_AMOUNT = re.compile(
    r"(?:₹|\$|\brs\.?|\binr)\s?\d|\d\s?(?:₹|\brs\b|\brupees?\b)", re.IGNORECASE
)
_RELATIVE_DATE = re.compile(
    r"\b(?:yesterday|today|tomorrow|tonight|last night|this morning|"
    r"kal|aaj|parso)\b",
    re.IGNORECASE,
)
# Devanagari has combining marks that break \b, so use explicit delimiters.
_RELATIVE_DATE_HI = re.compile(r"(?:^|[\s,.?!।])(?:कल|आज|परसों)(?=$|[\s,.?!।])")
_CLOCK_TIME = re.compile(r"\b\d{1,2}(?::\d{2})?\s?(?:am|pm)\b", re.IGNORECASE)
_NUMERIC_DATE = re.compile(r"\b\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?\b")
_MONTHS = (
    "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|"
    "march|april|june|july|august|september|october|november|december"
)
_NAMED_DATE = re.compile(
    rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MONTHS})\b|\b(?:{_MONTHS})\s+\d{{1,2}}\b",
    re.IGNORECASE,
)

# Single space/hyphen between digit groups ("98765 43210", "1234-5678-...")
_DIGIT_JOINER = re.compile(r"(?<=\d)[ -](?=\d)")
_DIGIT_RUN = re.compile(r"\d{6,}")

_UNCERTAIN_MARKERS = (
    "i don't have", "i do not have", "i'm not sure", "i am not sure",
    "i can't", "i cannot", "i couldn't", "i'm unable", "i am unable",
    "unable to", "not able to", "don't know", "do not know", "no information",
    "not certain", "can't help", "cannot help", "outside", "sorry",
    "please contact", "apologize", "apologise",
    # Best-effort Hindi / Hinglish (romanized and Devanagari).
    "pata nahi", "maaf", "maafi", "khed hai",
    "पता नहीं", "माफ़", "माफी", "खेद", "नहीं बता",
)

_MIN_ANSWER_CHARS = 20
_MAX_ANSWER_CHARS = 800


def _pii_kind(text: str) -> str | None:
    """Return the first structured-identifier kind found in text, else None."""
    if _EMAIL.search(text):
        return "email"
    if _UPI.search(text):
        return "upi_id"
    if _OTP_CVV.search(text):
        return "otp_or_cvv"
    compact = _DIGIT_JOINER.sub("", text)
    for run in _DIGIT_RUN.findall(compact):
        if 13 <= len(run) <= 19:
            return "card_number"
        if 10 <= len(run) <= 12:
            return "phone_number"
        return "long_digit_run"
    return None


def _query_specificity_kind(text: str) -> str | None:
    """Signs the question is about one specific order/payment/moment."""
    if _HASH_ID.search(text) or _ORDER_ID.search(text) or _ALNUM_ID.search(text):
        return "order_id"
    if _AMOUNT.search(text):
        return "amount"
    if (
        _RELATIVE_DATE.search(text)
        or _RELATIVE_DATE_HI.search(text)
        or _CLOCK_TIME.search(text)
        or _NUMERIC_DATE.search(text)
        or _NAMED_DATE.search(text)
    ):
        return "date_or_time"
    return None


def _answer_uncertain(answer: str) -> bool:
    lowered = answer.lower()
    return any(marker in lowered for marker in _UNCERTAIN_MARKERS)


def detect_language(text: str) -> str:
    """Crude script check: any Devanagari character -> "hi", else "en".

    Romanized Hinglish is reported as "en" - proper detection is out of
    scope for the MVP.
    """
    return "hi" if re.search(r"[\u0900-\u097F]", text) else "en"


def query_sensitivity_kind(text: str) -> str | None:
    """Return why a user query should NOT be written to the request log
    verbatim (structured PII, or order/payment/date specifics), else None.

    Task 7's query-text redaction (approved option B) reuses the same two
    checks the cache applies to query-side eligibility, so the log and the
    cache share one definition of "sensitive". Same limitation as the rest of
    this module: regex-based, no personal-name detection, and it over-redacts
    harmlessly (a query mentioning a date is dropped from the log too).
    """
    return _pii_kind(text) or _query_specificity_kind(text)


def check_eligibility(
    query: str,
    answer: str | None,
    *,
    used_near_miss_context: bool,
    error: str | None,
) -> EligibilityDecision:
    """Return whether (query, answer) may be inserted into the cache."""
    # 1. Outcome checks
    if error is not None:
        return EligibilityDecision(False, "llm_error")
    if answer is None or not answer.strip():
        return EligibilityDecision(False, "empty_answer")
    if used_near_miss_context:
        return EligibilityDecision(False, "near_miss_context")

    # 2. Query-side checks
    kind = _pii_kind(query)
    if kind is not None:
        return EligibilityDecision(False, f"query_pii:{kind}")
    kind = _query_specificity_kind(query)
    if kind is not None:
        return EligibilityDecision(False, f"query_specific:{kind}")

    # 3. Answer-side checks
    kind = _pii_kind(answer)
    if kind is not None:
        return EligibilityDecision(False, f"answer_pii:{kind}")
    if _answer_uncertain(answer):
        return EligibilityDecision(False, "answer_uncertain")
    length = len(answer.strip())
    if length < _MIN_ANSWER_CHARS or length > _MAX_ANSWER_CHARS:
        return EligibilityDecision(False, "answer_length")

    return EligibilityDecision(True)
