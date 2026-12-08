"""Task 7a verification: exercises the request log at its REAL default path.

Self-cleaning: removes the DB (and WAL side files) afterwards ONLY if this
script created them, so a pre-existing real log is never deleted. Pauses
before cleanup if --keep is passed, so `git check-ignore` can be run on the
actual files.

Run from backend/:  python scripts\\verify_request_log_db.py [--keep]
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import connection, request_log  # noqa: E402
from app.database.request_log import RequestLogRecord  # noqa: E402

KEEP = "--keep" in sys.argv


def main() -> None:
    db_path = connection.get_db_path()
    existed_before = db_path.exists()
    print(f"DB path: {db_path}")
    print(f"Existed before: {existed_before}")
    if existed_before:
        print("Refusing to run against a pre-existing log; move it aside first.")
        return

    try:
        rec = RequestLogRecord(
            cache_hit=True, threshold=0.87, lookup_latency_ms=12.3,
            total_latency_ms=12.3, matched_id="FAQ-001", matched_source="faq",
            origin="verify",
        )
        row_id = request_log.log_request(rec)
        print(f"First insert row id: {row_id}")
        print(f"File exists after insert: {db_path.exists()}")
        print(f"WAL side file present: {db_path.with_name(db_path.name + '-wal').exists()}")

        # Measure real single-insert cost (each call opens/commits/closes).
        times = []
        for _ in range(200):
            t = time.perf_counter()
            request_log.log_request(rec)
            times.append((time.perf_counter() - t) * 1000)
        times.sort()
        print(
            f"Insert cost over {len(times)} writes (ms): "
            f"median={statistics.median(times):.2f}  "
            f"p95={times[int(0.95 * len(times)) - 1]:.2f}  max={times[-1]:.2f}"
        )

        s = request_log.summary(origin="verify")
        print(f"summary(origin='verify'): total={s['total_requests']} "
              f"hits={s['cache_hits']} hit_rate={s['hit_rate']} "
              f"p95={s['p95_total_latency_ms']}")
        if KEEP:
            input("Files kept for git check-ignore; press Enter to clean up...")
    finally:
        for suffix in ("", "-wal", "-shm"):
            p = db_path.with_name(db_path.name + suffix)
            if p.exists():
                p.unlink()
        print("Cleaned up. DB exists now:", db_path.exists())


if __name__ == "__main__":
    main()
