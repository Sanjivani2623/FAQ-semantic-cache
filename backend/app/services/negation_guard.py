"""Task 11: a deliberately modest, keyword-based negation guard.

This is NOT a contradiction detector. It does one narrow thing: for the
specific intents the project plan calls out by example (cancel, return),
it checks whether the query negates that intent near the keyword while the
matched FAQ/cache text affirms it - e.g. "I cannot cancel my order" against
FAQ-006 ("Can I cancel my order after placing it?").

It can only turn a pass into a block. It never creates a hit on its own,
and it is only ever applied to a candidate that has ALREADY cleared the
similarity threshold (see cache_service.evaluate()).

Known limitations (explicit, not hidden):
- Keyword/window-based, not syntactic. It has no real understanding of
  negation scope. "I don't think I was charged for a return" would likely
  still be (incorrectly) flagged, because "don't" and "return" are within
  the window.
- A negation word that doesn't actually negate the intent still triggers
  a false veto - e.g. "I don't know how to cancel my order" is a genuine
  question, not a contradiction, but would be blocked.
- Only covers the "cancel" and "return" intents (the plan's own worked
  examples). Other categories (tracking, refunds, payments, delivery) are
  NOT covered - e.g. Q-062 ("I am not able to track my order at all.")
  will NOT be caught by this guard. That is a known gap, not a bug.
- Hindi/Hinglish coverage is a short hardcoded marker/keyword list
  (negation: नहीं / nahi / nahin / nhi; intents: कैंसिल / रद्द / रिटर्न /
  वापस / wapas / vapas), not a language model - it will miss spellings or
  synonyms not in these lists.
- Negation is checked on both the query and the matched document (an
  intent only counts as "affirmed" by the document if present there and
  NOT itself negated - see is_negation_mismatch()), so a negatively-phrased
  stored entry no longer breaks the guard. This only covers the two
  negation markers either side shares conceptually ("not"-family words);
  it is still keyword/window-based, with the same scope limits as above.
- Contraction normalization ("can't" -> "ca not") is crude and can leave
  meaningless leftover tokens (e.g. "ca"); harmless for detection purposes
  but a sign this is pattern-matching, not real tokenization.
"""
from __future__ import annotations

import re

# Window: how many tokens apart a negation marker and an intent keyword
# can be and still count as "negating that intent". Scoped deliberately
# tight-ish so a negation word elsewhere in a long sentence about a
# different topic doesn't cause a false veto.
_WINDOW = 5

# Negation markers, as whole tokens AFTER contraction normalization
# (see _normalize). Deliberately small and explicit - no bare "no", since
# "no" alone is too ambiguous ("no fee applies" is affirmative, not a
# negation of an intent).
_NEGATION_MARKERS = {
    "not",
    "cannot",
    "cant",
    "dont",
    "nahi",
    "nahin",
    "nhi",
    "नहीं",
}

# Intent keyword -> token set. Only the two intents the plan calls out.
_INTENT_KEYWORDS: dict[str, set[str]] = {
    "cancel": {
        "cancel",
        "cancels",
        "cancelled",
        "canceled",
        "cancelling",
        "canceling",
        "cancellation",
        "कैंसिल",
        "रद्द",
    },
    "return": {
        "return",
        "returns",
        "returned",
        "returning",
        "रिटर्न",
        "वापस",
        "wapas",
        "vapas",
    },
}

# Matches "n't" as in "can't", "don't", "won't", "isn't" etc. - replaced
# with " not" before tokenizing so "not" shows up as its own token. Applied
# AFTER curly-apostrophe normalization, so "can't" (curly U+2019) is caught
# the same as the straight-quote "can't".
_CONTRACTION_RE = re.compile(r"n't", re.IGNORECASE)

# Typographic/curly apostrophe (U+2019, "'"), as commonly produced by phone
# keyboard autocorrect and chat clients - normalized to the straight ASCII
# apostrophe so _CONTRACTION_RE (which only matches straight ') still fires.
_CURLY_APOSTROPHE_RE = re.compile("\u2019")

# Word-character tokenizer that also captures Devanagari code points
# (U+0900-U+097F), so Hindi tokens aren't silently dropped.
_TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+")


def _tokenize(text: str) -> list[str]:
    normalized = _CURLY_APOSTROPHE_RE.sub("'", text)
    normalized = _CONTRACTION_RE.sub(" not", normalized)
    return _TOKEN_RE.findall(normalized.lower())


def _negated_intents_in(tokens: list[str]) -> set[str]:
    """Return the set of intent keys that appear negated within _WINDOW
    tokens of a negation marker, anywhere in tokens.
    """
    marker_positions = [i for i, t in enumerate(tokens) if t in _NEGATION_MARKERS]
    if not marker_positions:
        return set()

    negated: set[str] = set()
    for intent_key, keywords in _INTENT_KEYWORDS.items():
        keyword_positions = [i for i, t in enumerate(tokens) if t in keywords]
        for kp in keyword_positions:
            if any(abs(kp - mp) <= _WINDOW for mp in marker_positions):
                negated.add(intent_key)
                break
    return negated


def _intents_present_in(tokens: list[str]) -> set[str]:
    """Which intent keys appear at all (negated or not) - callers combine
    this with _negated_intents_in() on the same tokens to find which
    intents are present AND affirmatively phrased (see
    is_negation_mismatch()).
    """
    present: set[str] = set()
    for intent_key, keywords in _INTENT_KEYWORDS.items():
        if any(t in keywords for t in tokens):
            present.add(intent_key)
    return present


def is_negation_mismatch(query_text: str, matched_document: str) -> bool:
    """True if query_text negates a cancel/return intent that
    matched_document affirms - i.e. this candidate should NOT be served
    as a cache hit despite clearing the similarity threshold.

    matched_document is NOT assumed to be phrased affirmatively (that
    assumption broke once generated answers get written back to the
    collection via cache_service.insert() - a stored question can itself
    be a negated query, e.g. "I cannot cancel my order."). So negation is
    checked on both sides: an intent only counts as "affirmed" by the
    document if it is present there AND not itself negated. A query that
    negates an intent the document ALSO negates (both phrased the same
    way) is a legitimate hit, not a mismatch.
    """
    query_tokens = _tokenize(query_text)
    negated_in_query = _negated_intents_in(query_tokens)
    if not negated_in_query:
        return False

    doc_tokens = _tokenize(matched_document)
    present_in_doc = _intents_present_in(doc_tokens)
    negated_in_doc = _negated_intents_in(doc_tokens)
    affirmed_in_doc = present_in_doc - negated_in_doc

    return bool(negated_in_query & affirmed_in_doc)
