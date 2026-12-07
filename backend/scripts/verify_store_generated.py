"""Task 5 verification: write-back of eligible Gemini answers via /api/v1/chat.

Runs the real app in-process (FastAPI TestClient) against the REAL embedding
model, ChromaDB store, and Gemini API. Makes a handful of live Gemini calls.
Self-cleaning: removes any cache entries it created, leaving chroma_db/ as it
found it, regardless of outcome.

Asserts only on invariants (never on what Gemini happens to say):
  - every miss reports exactly one of stored_entry_id / not_stored_reason
  - anything stored is then served as a HIT with the same matched_id
  - a query containing PII is never stored
  - with cache_store_generated=False nothing is stored
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.services import cache_service  # noqa: E402
from app.services.faq_index_service import faq_index_service  # noqa: E402

QUERIES = [
    "Do you offer gift wrapping for orders?",
    "Is there a minimum order value for free delivery?",
    "Do you deliver on public holidays?",
    "Where is order #48213? Call me on 9876543210",  # must NOT be stored
    "What is the airspeed velocity of an unladen swallow?",  # known near-miss band
]


def main() -> int:
    failures: list[str] = []
    with TestClient(app) as client:
        collection = faq_index_service.get_collection()
        before_ids = set(collection.get()["ids"])
        print(f"Baseline entries in collection: {len(before_ids)}")

        stored: list[tuple[str, str]] = []  # (query, entry_id)
        try:
            for q in QUERIES:
                r = client.post("/api/v1/chat", json={"query": q}).json()
                print(f"\nQ: {q}")
                print(
                    f"  cache_hit={r['cache_hit']} near_miss={r['used_near_miss_context']} "
                    f"stored={r['stored_entry_id']} reason={r['not_stored_reason']} "
                    f"error={r['error']}"
                )
                if r["cache_hit"]:
                    print(f"  (hit on {r['matched_id']} - not a miss, skipped)")
                    continue
                if (r["stored_entry_id"] is None) == (r["not_stored_reason"] is None):
                    failures.append(f"miss must report exactly one of stored/reason: {q}")
                if r["stored_entry_id"]:
                    stored.append((q, r["stored_entry_id"]))
                if "#48213" in q and r["stored_entry_id"]:
                    failures.append("PII query was stored!")

            print("\n--- Re-asking stored queries (expect HIT on the stored id) ---")
            for q, entry_id in stored:
                r = client.post("/api/v1/chat", json={"query": q}).json()
                print(
                    f"Q: {q}\n  cache_hit={r['cache_hit']} matched_id={r['matched_id']} "
                    f"similarity={r['similarity']}"
                )
                if not (r["cache_hit"] and r["matched_id"] == entry_id):
                    failures.append(f"stored entry not served as hit: {q}")

            print("\n--- cache_store_generated=False (expect nothing stored) ---")
            settings.cache_store_generated = False
            try:
                q = "Can I schedule a delivery for a specific time slot next week?"
                r = client.post("/api/v1/chat", json={"query": q}).json()
                print(
                    f"Q: {q}\n  cache_hit={r['cache_hit']} stored={r['stored_entry_id']} "
                    f"reason={r['not_stored_reason']}"
                )
                if not r["cache_hit"] and (
                    r["stored_entry_id"] is not None
                    or r["not_stored_reason"] != "store_disabled"
                ):
                    failures.append("store_disabled flag not respected")
            finally:
                settings.cache_store_generated = True
        finally:
            after_ids = set(collection.get()["ids"])
            for entry_id in after_ids - before_ids:
                cache_service.delete(entry_id)
            print(
                f"\nCleanup: removed {len(after_ids - before_ids)} entries; "
                f"collection now has {collection.count()} (baseline {len(before_ids)})."
            )
            if collection.count() != len(before_ids):
                failures.append("cleanup did not restore baseline count")

    print("\nRESULT:", "PASS" if not failures else "FAIL")
    for f in failures:
        print(" -", f)
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
