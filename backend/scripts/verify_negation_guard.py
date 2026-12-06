"""Verify Task 11: negation guard (app.services.negation_guard, wired into
cache_service.evaluate()).

Usage (from backend/, with the venv active):
    python scripts/verify_negation_guard.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.cache_service import evaluate
from app.services.embedding_service import embedding_service

embedding_service.load()

cases = [
    # Plan's own worked examples
    ("Can I cancel my order?", False, "should still hit (no negation)"),
    ("I cannot cancel my order.", True, "Q-061 - negation guard should block"),
    ("Can I return my order?", False, "should still hit (no negation)"),
    ("I cannot return my order.", True, "negation guard should block"),
    # Real eval-set negatives this guard is meant to catch
    ("I don't want to return this item anymore.", True, "Q-063"),
    ("I can't return this product, the app won't let me.", True, "Q-068"),
    ("मैं अपना ऑर्डर कैंसिल नहीं कर पा रहा हूं।", True, "Q-073 (Hindi)"),
    # Handoff's live repro example
    ("How can I NOT cancel my order?", True, "handoff repro example"),
    # Known false-veto limitation (documented, not fixed) - a genuine
    # question containing a negation marker near "cancel", with no real
    # contradiction intended.
    ("I don't know how to cancel my order, can you explain?", None,
     "KNOWN LIMITATION: likely false veto - documented, not a bug"),
    # Out-of-scope check: negation on an intent this guard does NOT cover
    # (tracking) - expected to still hit, since cancel/return are the only
    # intents implemented.
    ("I am not able to track my order at all.", None,
     "Q-062 - OUT OF SCOPE for this guard (not cancel/return) - expect still a hit"),
]

print(f"{'blocked?':<10}{'query'}")
for query_text, expect_blocked, note in cases:
    decision = evaluate(query_text)
    top = decision.match or (decision.candidates[0] if decision.candidates else None)
    print(f"Query: {query_text!r}  ({note})")
    if top:
        print(f"  Top candidate: {top.id} (similarity={top.similarity:.4f}): {top.document!r}")
    print(f"  is_hit={decision.is_hit}  negation_blocked={decision.negation_blocked}")
    if expect_blocked is not None:
        status = "OK" if decision.negation_blocked == expect_blocked else "UNEXPECTED"
        print(f"  -> {status} (expected negation_blocked={expect_blocked})")
    print()
