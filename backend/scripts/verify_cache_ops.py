"""Verify Task 10: cache hit/miss operations (insert, TTL/expiry, delete,
clear) on top of Task 9's threshold logic.

This test inserts and removes its own temporary entries - it ends by
confirming the FAQ corpus is still exactly 30 records, so re-running this
script never leaves the real persistent chroma_db/ in a different state
than it found it.

Usage (from backend/, with the venv active):
    python scripts/verify_cache_ops.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import cache_service
from app.services.embedding_service import embedding_service
from app.services.faq_index_service import faq_index_service

embedding_service.load()
faqs_before = faq_index_service.count()
print(f"FAQ collection count before test: {faqs_before}\n")

# --- 1. Insert a fresh cache entry and confirm it's retrievable as a hit ---
entry_id = cache_service.insert(
    question="Can I get a discount code for my next order?",
    answer="We occasionally send promo codes via app notifications and email - there's no general always-on discount code.",
    category="payments",
    language="en",
    cache_eligible=True,
    ttl_seconds=3600,
)
print(f"1) Inserted entry: {entry_id}")

result = cache_service.lookup("Can I get a discount code for my next order?")
print(
    f"   Lookup (exact text) -> is_hit={result.decision.is_hit}, "
    f"match={result.decision.match.id if result.decision.match else None}, "
    f"lookup_latency_ms={result.lookup_latency_ms:.2f}"
)
assert result.decision.is_hit and result.decision.match.id == entry_id, (
    "Expected the freshly-inserted entry to be retrieved as a hit for its own exact text"
)
print("   OK: freshly-inserted entry is retrievable and treated as a hit.\n")

# --- 2. Insert an already-expired entry and confirm expiry filtering works ---
expired_id = cache_service.insert(
    question="Can I get a discount code for my next order?",  # same text, different id
    answer="(this answer should never be served - it's already expired)",
    category="payments",
    language="en",
    cache_eligible=True,
    ttl_seconds=-10,  # expired 10 seconds ago
)
print(f"2) Inserted an already-expired entry: {expired_id}")

result = cache_service.lookup("Can I get a discount code for my next order?")
match_id = result.decision.match.id if result.decision.match else None
print(f"   Lookup again -> top match is now: {match_id}")
assert match_id != expired_id, "Expired entry must never be returned as a match"
print("   OK: expired entry was excluded from candidates.\n")

# --- 3. Delete: both the existing-entry and already-gone cases ---
deleted_existing = cache_service.delete(entry_id)
deleted_again = cache_service.delete(entry_id)  # already gone
print(f"3) delete(existing)={deleted_existing}, delete(already-deleted)={deleted_again}")
assert deleted_existing is True and deleted_again is False
print("   OK: delete() reports existence correctly.\n")

# Clean up the still-present expired entry too (delete() doesn't care about expiry).
cache_service.delete(expired_id)

# --- 4. clear() default scope: protects the FAQ corpus ---
cache_entry_a = cache_service.insert(
    question="Do you offer gift wrapping?",
    answer="Gift wrapping isn't available at this time.",
    category="delivery_and_shipping",
    language="en",
)
cache_entry_b = cache_service.insert(
    question="Can I schedule a delivery for tomorrow?",
    answer="All deliveries are on-demand (10-20 minutes) - scheduled delivery isn't supported yet.",
    category="delivery_and_shipping",
    language="en",
)
print(f"4) Inserted two more cache entries: {cache_entry_a}, {cache_entry_b}")

cleared_count = cache_service.clear(include_faqs=False)
faqs_after_scoped_clear = faq_index_service.count()
print(f"   clear(include_faqs=False) deleted {cleared_count} entries")
print(f"   FAQ collection count after scoped clear: {faqs_after_scoped_clear}")
assert cleared_count == 2, f"Expected exactly 2 cache entries cleared, got {cleared_count}"
assert faqs_after_scoped_clear == faqs_before, "FAQ corpus must be untouched by a scoped clear()"
print("   OK: scoped clear() removed only cache entries, FAQ corpus untouched.\n")

print(f"FAQ collection count still intact: {faq_index_service.count()} (expected {faqs_before})\n")

# --- 5. clear(include_faqs=True): true full wipe, then rebuild immediately.
# Wrapped in try/finally so the real persistent collection is restored to its
# normal state (30 FAQs, no cache entries) even if an assertion below fails.
try:
    wiped_count = cache_service.clear(include_faqs=True)
    count_after_full_wipe = faq_index_service.count()
    print(f"5) clear(include_faqs=True) deleted {wiped_count} entries")
    print(f"   Collection count immediately after full wipe: {count_after_full_wipe}")
    assert count_after_full_wipe == 0, "Full wipe should leave the collection empty"
    print("   OK: include_faqs=True performs a true full wipe.")
finally:
    rebuilt = faq_index_service.build()
    print(f"   Rebuilt FAQ corpus via faq_index_service.build(): {rebuilt} records")

final_count = faq_index_service.count()
print(f"\nFinal FAQ collection count: {final_count} (expected {faqs_before})")
assert final_count == faqs_before, "Repo state was not fully restored - investigate before continuing"
print("\nAll Task 10 checks passed. Persistent chroma_db/ restored to its original state.")
