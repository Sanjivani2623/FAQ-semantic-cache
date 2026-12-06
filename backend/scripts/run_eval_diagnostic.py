"""Task 12: run the full 100-query evaluation set through cache_service.evaluate()
exactly as it behaves today (threshold=0.87 + Task 11's negation guard), and
bucket the outcomes for human review.

This is NOT Day 3's formal five-threshold benchmark (precision/recall/latency
across 0.75-0.95). It's Day 1's "repeatable tests" deliverable: a single pass
at the current provisional configuration, to see what passes, what doesn't,
and why - before writing curated pytest regression tests.

Usage (from backend/, with the venv active):
    python scripts/run_eval_diagnostic.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.cache_service import evaluate
from app.services.embedding_service import embedding_service

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "evaluation_queries.json"

embedding_service.load()

with open(DATA_PATH, encoding="utf-8") as f:
    queries = json.load(f)

correct_positive = []
false_negative = []  # expected positive, but missed or matched the wrong FAQ
correct_negative = []
false_positive = []  # expected negative, but served as a hit

for q in queries:
    decision = evaluate(q["query_text"])
    top = decision.candidates[0] if decision.candidates else None

    if q["expected_match"] == "positive":
        if decision.is_hit and decision.match and decision.match.id == q["expected_faq_id"]:
            correct_positive.append(q)
        else:
            false_negative.append((q, decision, top))
    else:  # negative
        if not decision.is_hit:
            correct_negative.append(q)
        else:
            false_positive.append((q, decision, top))

total = len(queries)
pos_total = sum(1 for q in queries if q["expected_match"] == "positive")
neg_total = total - pos_total

print(f"Total queries: {total}  (positive={pos_total}, negative={neg_total})")
print(f"Correct positive: {len(correct_positive)}/{pos_total}")
print(f"Correct negative: {len(correct_negative)}/{neg_total}")
print(f"False negatives (missed or wrong-FAQ positive): {len(false_negative)}")
print(f"False positives (wrongly served negative): {len(false_positive)}")
print()
print("=" * 70)
print(f"FALSE POSITIVES ({len(false_positive)}) - expected negative, but served as hit")
print("=" * 70)
for q, decision, top in false_positive:
    print(f"[{q['query_id']}] {q['query_text']!r}")
    print(f"  expected_faq_id={q['expected_faq_id']}  category={q['category']}  language={q['language']}")
    print(f"  -> SERVED: {decision.match.id} (sim={decision.match.similarity:.4f}): {decision.match.document!r}")
    print()

print("=" * 70)
print(f"FALSE NEGATIVES ({len(false_negative)}) - expected positive, missed or wrong FAQ")
print("=" * 70)
for q, decision, top in false_negative:
    print(f"[{q['query_id']}] {q['query_text']!r}")
    print(f"  expected_faq_id={q['expected_faq_id']}  category={q['category']}  language={q['language']}")
    if top:
        print(f"  top candidate: {top.id} (sim={top.similarity:.4f}): {top.document!r}")
    else:
        print("  no candidates returned at all")
    print(f"  is_hit={decision.is_hit}  negation_blocked={decision.negation_blocked}")
    print()
