"""Day 3 Step 5 retry: redo ONLY the specific Gemini calls that failed with
429 RESOURCE_EXHAUSTED (free-tier 15 req/min) during the first run of
run_day3_step5_comparison.py. Paced at 5s between every real Gemini call to
stay under the 15/min cap with margin. Updates
backend/evaluation/step5_comparison_results.json in place; does not
re-touch any call that already succeeded.

Failed calls identified from the first run's JSON output (not re-detected
here - this script is deliberately a fixed, named list, same reproducibility
reasoning as the original query-id list):
  direct only:        Q-079, Q-078
  direct + miss call:  Q-086, Q-089, Q-096, Q-100
  subtest "without":   Q-068, Q-100 (Q-100's "with" = its miss call, retried above)

Usage (from backend/, venv active, $env:PYTHONUTF8="1" set first):
    python scripts\\run_day3_step5_retry.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.request_log import RequestLogRecord, log_request
from app.services import cache_service
from app.services.embedding_service import embedding_service
from app.services.llm_service import llm_service

RESULTS_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "step5_comparison_results.json"
PACE_SECONDS = 5.0

RETRY_DIRECT = {"Q-079", "Q-078", "Q-086", "Q-089", "Q-096", "Q-100"}
RETRY_MISS_CALL = {"Q-086", "Q-089", "Q-096", "Q-100"}
RETRY_SUBTEST_WITHOUT = {"Q-068", "Q-100"}


def paced_call(fn, *args, **kwargs):
    result = fn(*args, **kwargs)
    time.sleep(PACE_SECONDS)
    return result


def run() -> None:
    print("Loading embedding model...")
    embedding_service.load()

    records = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    by_id = {r["query_id"]: r for r in records}

    for qid in sorted(RETRY_DIRECT | RETRY_MISS_CALL | RETRY_SUBTEST_WITHOUT):
        rec = by_id[qid]
        query_text = rec["query_text"]
        print(f"Retrying {qid}: {query_text!r}")

        if qid in RETRY_DIRECT:
            direct = paced_call(llm_service.generate_answer, query_text, candidates=[], threshold=0.87)
            rec["direct"] = {
                "latency_ms": direct.latency_ms,
                "error": direct.error,
                "answer": direct.answer,
                "prompt_tokens": direct.prompt_tokens,
                "completion_tokens": direct.completion_tokens,
            }
            log_request(RequestLogRecord(
                cache_hit=False, threshold=0.87, lookup_latency_ms=0.0,
                total_latency_ms=direct.latency_ms, query_text=query_text,
                origin="benchmark", llm_error=direct.error,
                prompt_tokens=direct.prompt_tokens, completion_tokens=direct.completion_tokens,
                llm_latency_ms=direct.latency_ms,
                not_stored_reason="step5_retry_direct",
            ))
            print(f"    direct: {direct.latency_ms:.0f} ms, error={direct.error}")

        if qid in RETRY_MISS_CALL:
            # Cache lookup itself succeeded the first time (no Gemini call) -
            # redo it fresh rather than trusting the stale recorded decision,
            # it's free and guarantees the candidate list is current.
            lookup_result = cache_service.lookup(query_text, source="faq")
            decision = lookup_result.decision
            miss_answer = paced_call(
                llm_service.generate_answer, query_text,
                candidates=decision.candidates, threshold=decision.threshold,
            )
            total_latency = lookup_result.lookup_latency_ms + miss_answer.latency_ms
            rec["cache_assisted"]["total_latency_ms"] = total_latency
            rec["cache_assisted"]["llm_latency_ms"] = miss_answer.latency_ms
            rec["cache_assisted"]["answer"] = miss_answer.answer
            rec["cache_assisted"]["used_near_miss_context"] = miss_answer.used_near_miss_context
            rec["cache_assisted"]["near_miss_id"] = miss_answer.near_miss_id
            rec["cache_assisted"]["error"] = miss_answer.error
            log_request(RequestLogRecord(
                cache_hit=False, threshold=decision.threshold,
                lookup_latency_ms=lookup_result.lookup_latency_ms,
                total_latency_ms=total_latency, query_text=query_text,
                origin="benchmark",
                top_candidate_id=decision.candidates[0].id if decision.candidates else None,
                top_similarity=decision.candidates[0].similarity if decision.candidates else None,
                negation_blocked=decision.negation_blocked,
                used_near_miss_context=miss_answer.used_near_miss_context,
                near_miss_id=miss_answer.near_miss_id,
                llm_error=miss_answer.error,
                prompt_tokens=miss_answer.prompt_tokens, completion_tokens=miss_answer.completion_tokens,
                llm_latency_ms=miss_answer.latency_ms,
                not_stored_reason="step5_retry_miss_call",
            ))
            print(
                f"    cache-assisted miss: near_miss={miss_answer.used_near_miss_context} "
                f"({miss_answer.near_miss_id}), {total_latency:.1f} ms, error={miss_answer.error}"
            )
            if qid == "Q-100" and "near_miss_subtest" in rec:
                rec["near_miss_subtest"]["with_context_answer"] = miss_answer.answer

        if qid in RETRY_SUBTEST_WITHOUT and "near_miss_subtest" in rec:
            without_context = paced_call(
                llm_service.generate_answer, query_text, candidates=[], threshold=0.87
            )
            rec["near_miss_subtest"]["without_context_answer"] = without_context.answer
            rec["near_miss_subtest"]["without_context_error"] = without_context.error
            log_request(RequestLogRecord(
                cache_hit=False, threshold=0.87, lookup_latency_ms=0.0,
                total_latency_ms=without_context.latency_ms, query_text=query_text,
                origin="benchmark", llm_error=without_context.error,
                prompt_tokens=without_context.prompt_tokens,
                completion_tokens=without_context.completion_tokens,
                llm_latency_ms=without_context.latency_ms,
                not_stored_reason="step5_retry_subtest_without_context",
            ))
            print(f"    subtest without-context: error={without_context.error}")

    RESULTS_PATH.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    print()
    print(f"Retry complete. Updated results written to: {RESULTS_PATH}")

    # Final check: any remaining errors anywhere in the dataset?
    remaining_errors = []
    for r in records:
        if r["direct"].get("error"):
            remaining_errors.append(f"{r['query_id']} direct")
        if r["cache_assisted"].get("error"):
            remaining_errors.append(f"{r['query_id']} cache_assisted miss")
        sub = r.get("near_miss_subtest")
        if sub and sub.get("without_context_error"):
            remaining_errors.append(f"{r['query_id']} subtest-without-context")
    if remaining_errors:
        print(f"STILL FAILING after retry: {remaining_errors}")
    else:
        print("No remaining errors in the dataset.")


if __name__ == "__main__":
    run()
