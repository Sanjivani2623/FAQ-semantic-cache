"""Scratch script: sanity-check embedding similarity scores on sample pairs
from the real dataset, before committing to any similarity threshold.
"""
import json

import numpy as np

from app.services.embedding_service import embedding_service

faqs = {f["faq_id"]: f for f in json.load(open("data/faqs.json", encoding="utf-8"))}
queries = json.load(open("data/evaluation_queries.json", encoding="utf-8"))

sample_ids = [
    "Q-001", "Q-002", "Q-011", "Q-021", "Q-041", "Q-051",  # positives (paraphrases)
    "Q-061", "Q-062", "Q-076", "Q-079",                     # negatives (negation/contradiction)
    "Q-086", "Q-089", "Q-100",                              # unrelated
]

for qid in sample_ids:
    q = next(x for x in queries if x["query_id"] == qid)
    faq_id = q["expected_faq_id"]
    if faq_id:
        faq_text = faqs[faq_id]["canonical_question"]
        vecs = embedding_service.encode([q["query_text"], faq_text])
        sim = float(np.dot(vecs[0], vecs[1]))
        sim_str = f"{sim:.4f}"
    else:
        faq_text = "(no FAQ - unrelated)"
        sim_str = "N/A"
    print(f"{qid:6} [{q['expected_match']:8}] sim={sim_str:<7} | '{q['query_text'][:45]}' vs '{faq_text[:45]}'")
