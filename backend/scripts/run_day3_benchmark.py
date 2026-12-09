"""Day 3 Step 3: the REAL five-threshold benchmark run against the actual
data/chroma_db FAQ index (read-only - run_benchmark() never inserts,
deletes, or clears anything). Results are persisted to the real
backend/data/request_log.db's eval_run/eval_result tables.

Ground-rule compliance:
- Computes a logical-content hash of the WHOLE real chroma_db collection
  (ids/documents/metadatas, not raw file bytes - those are expected to
  change on mere read, see HANDOFF.md) before and after, and asserts they
  match, so this run is provably non-mutating.
- No Gemini calls (run_benchmark() never calls llm_service).
- Never writes to request_log (persists to eval_run/eval_result instead).
- These are REAL measured numbers from this one real run - not invented,
  not from a smaller/isolated index.

Usage (from backend/, with the venv active, and $env:PYTHONUTF8="1" set
first so Hindi/Hinglish query text in the output doesn't crash on Windows'
default console codepage):
    python scripts/run_day3_benchmark.py
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.eval_log import save_benchmark_result
from app.services.embedding_service import embedding_service
from app.services.faq_index_service import faq_index_service
from evaluation.benchmark import run_benchmark


def _logical_hash() -> str:
    """ids + documents + metadatas of EVERY entry (FAQ or runtime cache) in
    the real collection, order-independent. Raw chroma_db file bytes are
    expected to change on a mere read (HNSW re-persist) - this is the
    content-level check that actually matters.
    """
    collection = faq_index_service.get_collection()
    data = collection.get(include=["documents", "metadatas"])
    rows = sorted(
        zip(data["ids"], data["documents"], data["metadatas"]), key=lambda r: r[0]
    )
    canonical = json.dumps(rows, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


print("Loading embedding model...")
embedding_service.load()

print("Computing logical-content hash of real chroma_db BEFORE the run...")
before_hash = _logical_hash()
before_count = faq_index_service.count()

print(
    f"Running the real 5-threshold benchmark (3 repetitions, "
    f"{before_count} entries in the live collection, FAQ-only search)..."
)
result = run_benchmark()  # defaults: 5 thresholds, 3 repetitions, top_k=3

print("Computing logical-content hash AFTER the run...")
after_hash = _logical_hash()
after_count = faq_index_service.count()

assert before_count == after_count, (
    f"Entry count changed! before={before_count} after={after_count}"
)
assert before_hash == after_hash, (
    "Logical content of chroma_db changed! This run must have mutated "
    "something - investigate before trusting these numbers."
)
print(
    f"Confirmed: chroma_db logical content unchanged "
    f"({before_count} entries, hash {before_hash[:16]}...)."
)

print("Persisting to eval_run / eval_result...")
run_id = save_benchmark_result(result)
print(f"Saved as eval_run id={run_id}.")


# ---- Run conditions + latency ----
rc = result.run_conditions
lat = result.latency
print()
print("=" * 78)
print("RUN CONDITIONS")
print("=" * 78)
print(f"embedding_model : {rc.embedding_model}")
print(f"dataset_size    : {rc.dataset_size}  (positives={rc.total_positives}, negatives={rc.total_negatives})")
print(f"repetitions     : {rc.repetitions}   top_k: {rc.top_k}")
print(f"platform        : {rc.platform}")
print(f"processor       : {rc.processor}   cpu_count: {rc.cpu_count}")
print()
print("LATENCY (threshold-independent - measured once, real CPU timings)")
print(f"  embed : avg {lat.avg_embed_ms:.2f} ms   p95 {lat.p95_embed_ms:.2f} ms")
print(f"  query : avg {lat.avg_query_ms:.2f} ms   p95 {lat.p95_query_ms:.2f} ms")
print(f"  total : avg {lat.avg_total_ms:.2f} ms   p95 {lat.p95_total_ms:.2f} ms")
print(f"  samples: {lat.samples}")

# ---- Per-threshold summary table ----
print()
print("=" * 78)
print("PER-THRESHOLD RESULTS")
print("=" * 78)
header = (
    f"{'thr':>5} {'TP':>4} {'FP':>4} {'FN':>4} {'TN':>4} {'wrong':>6} "
    f"{'prec':>7} {'recall':>7} {'hit%':>6}"
)
print(header)
print("-" * len(header))
for t in sorted(result.thresholds):
    r = result.thresholds[t]
    prec = f"{r.precision:.3f}" if r.precision is not None else "    n/a"
    rec = f"{r.recall:.3f}" if r.recall is not None else "    n/a"
    print(
        f"{t:>5.2f} {r.true_positives:>4} {r.false_positives:>4} "
        f"{r.false_negatives:>4} {r.true_negatives:>4} {r.wrong_match_hits:>6} "
        f"{prec:>7} {rec:>7} {r.hit_rate*100:>5.1f}%"
    )

# ---- Full FP/FN dump, per threshold, to a JSON file for review ----
out_path = Path(__file__).resolve().parents[1] / "evaluation" / "last_run_examples.json"
dump = {
    f"{t:.2f}": {
        "false_positive_examples": [asdict(e) for e in r.false_positive_examples],
        "false_negative_examples": [asdict(e) for e in r.false_negative_examples],
    }
    for t, r in result.thresholds.items()
}
out_path.write_text(json.dumps(dump, indent=2, ensure_ascii=False), encoding="utf-8")
print()
print(f"Full FP/FN example lists for all thresholds written to: {out_path}")
