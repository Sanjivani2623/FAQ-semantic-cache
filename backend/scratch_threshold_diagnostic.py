"""Scratch diagnostic (NOT the official Day 3 benchmark): for every query, find its
single best-matching FAQ by cosine similarity, and see whether positive/negative
expected_match labels actually separate cleanly at any of the plan's five candidate
thresholds. This tells us, before we build ChromaDB on top of it, whether this model
is viable at all for this dataset.
"""
import json

import numpy as np

from app.services.embedding_service import embedding_service

faqs = json.load(open("data/faqs.json", encoding="utf-8"))
queries = json.load(open("data/evaluation_queries.json", encoding="utf-8"))

faq_ids = [f["faq_id"] for f in faqs]
faq_vecs = embedding_service.encode([f["canonical_question"] for f in faqs])

results = []
for q in queries:
    qvec = embedding_service.encode([q["query_text"]])[0]
    sims = faq_vecs @ qvec  # cosine similarity to every FAQ (both are unit-normalized)
    best_idx = int(np.argmax(sims))
    results.append({
        "query_id": q["query_id"],
        "expected_match": q["expected_match"],
        "expected_faq_id": q["expected_faq_id"],
        "best_faq_id": faq_ids[best_idx],
        "best_sim": float(sims[best_idx]),
        "correct_faq": q["expected_faq_id"] == faq_ids[best_idx] if q["expected_faq_id"] else None,
    })

pos = [r for r in results if r["expected_match"] == "positive"]
neg = [r for r in results if r["expected_match"] == "negative"]

pos_sims = sorted(r["best_sim"] for r in pos)
neg_sims = sorted(r["best_sim"] for r in neg)

print(f"POSITIVES (n={len(pos)}): min={pos_sims[0]:.4f} p25={pos_sims[len(pos)//4]:.4f} "
      f"median={pos_sims[len(pos)//2]:.4f} p75={pos_sims[3*len(pos)//4]:.4f} max={pos_sims[-1]:.4f}")
print(f"NEGATIVES (n={len(neg)}): min={neg_sims[0]:.4f} p25={neg_sims[len(neg)//4]:.4f} "
      f"median={neg_sims[len(neg)//2]:.4f} p75={neg_sims[3*len(neg)//4]:.4f} max={neg_sims[-1]:.4f}")
print()

print("Also: how many of the 60 positives retrieved the WRONG FAQ as their single best match?")
wrong_faq = [r for r in pos if r["correct_faq"] is False]
print(f"  {len(wrong_faq)} / {len(pos)} positives did not even retrieve their own expected FAQ as the top match.")
for r in wrong_faq:
    print(f"    {r['query_id']}: expected {r['expected_faq_id']}, got {r['best_faq_id']} (sim={r['best_sim']:.4f})")

print()
print("Threshold sweep - for each candidate threshold, how many positives would be MISSED")
print("(recall loss) and how many negatives would INCORRECTLY pass (false-positive risk):")
for t in [0.75, 0.80, 0.85, 0.90, 0.95]:
    missed = sum(1 for r in pos if r["best_sim"] < t)
    false_pos = sum(1 for r in neg if r["best_sim"] >= t)
    print(f"  threshold={t:.2f} -> positives missed: {missed}/{len(pos)}  |  negatives wrongly passing: {false_pos}/{len(neg)}")
