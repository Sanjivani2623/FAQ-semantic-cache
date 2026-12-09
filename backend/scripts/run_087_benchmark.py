"""Day 3 Step 3 follow-up: get threshold=0.87's exact real numbers, the
same way run_day3_benchmark.py did for the five plan thresholds - against
the REAL data/chroma_db (read-only, non-mutating, verified via a logical-
content hash before/after), persisted as its own eval_run row (separate
from eval_run id=1), with its own FP/FN example dump file so it does not
overwrite evaluation/last_run_examples.json.

Usage (from backend/, venv active, $env:PYTHONUTF8="1" set first):
    python scripts/run_087_benchmark.py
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
    f"Running threshold=0.87 only (3 repetitions, {before_count} entries, "
    f"FAQ-only search) against the real index..."
)
result = run_benchmark(thresholds=[0.87])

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

print("Persisting to eval_run / eval_result (new run, separate from id=1)...")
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

print()
print("=" * 78)
print("THRESHOLD 0.87 RESULT")
print("=" * 78)
r = result.thresholds[0.87]
prec = f"{r.precision:.3f}" if r.precision is not None else "n/a"
rec = f"{r.recall:.3f}" if r.recall is not None else "n/a"
print(f"TP={r.true_positives}  FP={r.false_positives}  FN={r.false_negatives}  TN={r.true_negatives}  wrong-FAQ={r.wrong_match_hits}")
print(f"precision={prec}  recall={rec}  hit_rate={r.hit_rate*100:.1f}%")

out_path = Path(__file__).resolve().parents[1] / "evaluation" / "last_run_examples_087.json"
dump = {
    "0.87": {
        "false_positive_examples": [asdict(e) for e in r.false_positive_examples],
        "false_negative_examples": [asdict(e) for e in r.false_negative_examples],
    }
}
out_path.write_text(json.dumps(dump, indent=2, ensure_ascii=False), encoding="utf-8")
print()
print(f"Full FP/FN example lists for 0.87 written to: {out_path}")
