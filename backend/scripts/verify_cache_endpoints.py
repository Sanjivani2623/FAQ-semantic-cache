"""Task 6 verification: DELETE /api/v1/cache/entries/{id}, POST /api/v1/cache/clear,
GET /api/v1/cache/entries, and GET /api/v1/cache/stats.

Uses FastAPI's TestClient (no uvicorn, no Gemini call). Inserts its own
throwaway cache entries and leaves the index at 30 FAQs regardless of outcome.
Run from backend/:  python scripts\\verify_cache_endpoints.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import cache_service  # noqa: E402
from app.services.faq_index_service import faq_index_service  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"[{'PASS' if ok else 'FAIL'}] {label} {detail}")
    if not ok:
        failures.append(label)


def main() -> None:
    with TestClient(app) as client:
        try:
            faq_count = faq_index_service.count()
            check("starts with 30 FAQs", faq_count == 30, f"(count={faq_count})")

            # 1. delete one generated entry
            eid = cache_service.insert("Verify entry A?", "Answer A", "generated", "en")
            r = client.delete(f"/api/v1/cache/entries/{eid}")
            check("DELETE generated entry -> 200", r.status_code == 200, str(r.json()))
            r = client.delete(f"/api/v1/cache/entries/{eid}")
            check("DELETE same id again -> 404", r.status_code == 404, r.text)

            # 2. FAQ protected
            r = client.delete("/api/v1/cache/entries/FAQ-001")
            check("DELETE FAQ-001 -> 403", r.status_code == 403, r.text)
            check("FAQ-001 still present", faq_index_service.count() == 30)

            # 3. unknown id
            r = client.delete("/api/v1/cache/entries/CACHE-doesnotexist")
            check("DELETE unknown id -> 404", r.status_code == 404)

            # 4. clear removes only generated entries
            cache_service.insert("Verify entry B?", "Answer B", "generated", "en")
            cache_service.insert("Verify entry C?", "Answer C", "generated", "en")
            r = client.post("/api/v1/cache/clear")
            check("POST clear -> 200, deleted=2", r.status_code == 200 and r.json() == {"deleted": 2}, str(r.json()))
            check("FAQs untouched after clear", faq_index_service.count() == 30)

            # 5. clear on already-clean cache
            r = client.post("/api/v1/cache/clear")
            check("POST clear again -> deleted=0", r.json() == {"deleted": 0}, str(r.json()))

            # 6. GET /cache/stats on a clean (FAQs-only) cache
            r = client.get("/api/v1/cache/stats")
            check("GET stats -> 200", r.status_code == 200, r.text)
            stats = r.json()
            check(
                "stats: 30 total / 30 faq / 0 generated / 0 expired",
                stats == {
                    "total_entries": 30,
                    "faq_entries": 30,
                    "generated_entries": 0,
                    "expired_entries": 0,
                    "similarity_threshold": stats.get("similarity_threshold"),
                    "cache_ttl_seconds": stats.get("cache_ttl_seconds"),
                },
                str(stats),
            )

            # 7. insert two generated entries (one already-expired) and recheck stats
            eid_live = cache_service.insert("Verify entry D?", "Answer D", "generated", "en")
            eid_expired = cache_service.insert(
                "Verify entry E?", "Answer E", "generated", "en", ttl_seconds=-1
            )
            r = client.get("/api/v1/cache/stats")
            stats = r.json()
            check(
                "stats after insert: 32 total / 2 generated / 1 expired",
                stats["total_entries"] == 32
                and stats["faq_entries"] == 30
                and stats["generated_entries"] == 2
                and stats["expired_entries"] == 1,
                str(stats),
            )

            # 8. GET /cache/entries filtering
            r = client.get("/api/v1/cache/entries", params={"source": "cache"})
            check("GET entries?source=cache -> 200", r.status_code == 200, r.text)
            cache_entries = r.json()
            check(
                "entries?source=cache -> count=2, both ids present",
                cache_entries["count"] == 2
                and {e["id"] for e in cache_entries["entries"]} == {eid_live, eid_expired},
                str(cache_entries),
            )
            expired_flags = {e["id"]: e["expired"] for e in cache_entries["entries"]}
            check(
                "entries: expired flag correct per entry",
                expired_flags.get(eid_live) is False and expired_flags.get(eid_expired) is True,
                str(expired_flags),
            )

            r = client.get("/api/v1/cache/entries", params={"source": "faq"})
            faq_entries = r.json()
            check(
                "entries?source=faq -> count=30, all un-expired, no created_at",
                faq_entries["count"] == 30
                and all(not e["expired"] and e["created_at"] is None for e in faq_entries["entries"]),
                f"count={faq_entries['count']}",
            )

            r = client.get("/api/v1/cache/entries")
            all_entries = r.json()
            check("entries (default source=all) -> count=32", all_entries["count"] == 32, str(all_entries["count"]))

            # 9. expired entry must never be served as a cache hit
            lookup_result = cache_service.lookup("Verify entry E?")
            check(
                "expired generated entry is not returned as a hit",
                lookup_result.decision.is_hit is False
                or (lookup_result.decision.match is not None and lookup_result.decision.match.id != eid_expired),
                str(lookup_result.decision.is_hit),
            )
        finally:
            cache_service.clear()  # self-clean any leftover generated entries

    print("\nALL PASSED" if not failures else f"\nFAILED: {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
