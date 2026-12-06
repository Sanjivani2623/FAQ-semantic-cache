"""Verify Task 9: configurable threshold validation (cache_service.evaluate).

Usage (from backend/, with the venv active):
    python scripts/verify_threshold.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.services.cache_service import evaluate
from app.services.embedding_service import embedding_service

embedding_service.load()
print(f"Configured similarity_threshold: {settings.similarity_threshold}\n")

cases = [
    ("Where can I see my order's live location?", "FAQ-001", True, "real positive paraphrase"),
    ("Who delivers faster, you or other apps?", None, False, "real unrelated negative (Q-078)"),
    ("How can I NOT cancel my order?", None, None, "known negation gap - expect threshold alone can't catch this"),
]

for query_text, expected_id, expected_hit, note in cases:
    decision = evaluate(query_text)
    top = decision.match or (decision.candidates[0] if decision.candidates else None)
    print(f"Query: {query_text!r}  ({note})")
    if top:
        print(f"  Top candidate: {top.id} (similarity={top.similarity:.4f}): {top.document!r}")
    print(f"  is_hit={decision.is_hit}  match={decision.match.id if decision.match else None}")
    if expected_hit is not None:
        status = "OK" if decision.is_hit == expected_hit else "UNEXPECTED"
        print(f"  -> {status} (expected is_hit={expected_hit})")
    print()
