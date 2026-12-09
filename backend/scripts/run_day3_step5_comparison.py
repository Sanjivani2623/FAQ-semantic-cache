"""Day 3 Step 5: direct-LLM vs cache-assisted comparison. REAL Gemini calls -
run only after explicit user approval (see HANDOFF.md).

Methodology (as proposed to and approved by the user):
- Fixed, named subset of 20 eval queries (not resampled live) - reproducible.
- "Direct LLM": generate_answer() with an EMPTY candidate list, so no cache
  lookup happens at all and no near-miss context is possible - this is the
  "skip the cache entirely" baseline.
- "Cache-assisted": a real cache_service.lookup(source="faq") (frozen FAQ
  corpus only, same convention as Step 2/3's benchmark, so this doesn't
  depend on whatever happens to already be in the dev cache). On a hit, no
  Gemini call. On a miss, generate_answer() is called with the REAL ranked
  candidate list - this may or may not use near-miss context, exactly like
  production /chat.
- cache_store_generated is NOT used here (this script never calls
  cache_service.insert()) - nothing is written back to data/chroma_db,
  so the real index is left untouched, same ground rule as Step 2/3.
- Near-miss sub-test: for cache-assisted misses where
  used_near_miss_context=True, also make a second, paired "without context"
  call (empty candidate list) on the SAME query, so the two answers can be
  compared. Capped at 4 pairs, per the approved plan.
- Sequential calls throughout (approved: avoids rate-limit noise).
- Every request logged to request_log with origin="benchmark" (not "chat"),
  so analytics.summary()'s default chat-only view is unaffected.

Usage (from backend/, venv active, $env:PYTHONUTF8="1" set first):
    python scripts/run_day3_step5_comparison.py
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database.request_log import RequestLogRecord, log_request
from app.services import cache_service
from app.services.embedding_service import embedding_service
from app.services.llm_service import llm_service

SAMPLE_QUERY_IDS = [
    "Q-001", "Q-002", "Q-011", "Q-025", "Q-031", "Q-041", "Q-055", "Q-012",
    "Q-024", "Q-003", "Q-061", "Q-068", "Q-079", "Q-076", "Q-082", "Q-078",
    "Q-086", "Q-089", "Q-096", "Q-100",
]
MAX_NEAR_MISS_PAIRS = 4

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "evaluation_queries.json"
OUT_PATH = Path(__file__).resolve().parents[1] / "evaluation" / "step5_comparison_results.json"


def load_queries() -> dict[str, dict]:
    all_queries = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    by_id = {q["query_id"]: q for q in all_queries}
    missing = [qid for qid in SAMPLE_QUERY_IDS if qid not in by_id]
    if missing:
        raise ValueError(f"Query ids not found in evaluation_queries.json: {missing}")
    return by_id


def run() -> None:
    print("Loading embedding model...")
    embedding_service.load()

    queries = load_queries()
    near_miss_pairs_done = 0
    results: list[dict] = []

    for i, qid in enumerate(SAMPLE_QUERY_IDS, start=1):
        q = queries[qid]
        query_text = q["query_text"]
        print(f"[{i}/{len(SAMPLE_QUERY_IDS)}] {qid} ({q['language']}): {query_text!r}")

        # ---- Direct LLM: no cache lookup, empty candidates forces a plain prompt ----
        direct = llm_service.generate_answer(query_text, candidates=[], threshold=0.87)
        log_request(RequestLogRecord(
            cache_hit=False,
            threshold=0.87,
            lookup_latency_ms=0.0,
            total_latency_ms=direct.latency_ms,
            query_text=query_text,
            origin="benchmark",
            llm_error=direct.error,
            prompt_tokens=direct.prompt_tokens,
            completion_tokens=direct.completion_tokens,
            llm_latency_ms=direct.latency_ms,
        ))
        print(f"    direct: {direct.latency_ms:.0f} ms, error={direct.error}")

        # ---- Cache-assisted: real lookup against the frozen FAQ corpus ----
        lookup_result = cache_service.lookup(query_text, source="faq")
        decision = lookup_result.decision
        cache_assisted_record: dict = {
            "query_id": qid,
            "query_text": query_text,
            "language": q["language"],
            "expected_faq_id": q["expected_faq_id"],
            "expected_match": q["expected_match"],
            "direct": {
                "latency_ms": direct.latency_ms,
                "error": direct.error,
                "answer": direct.answer,
                "prompt_tokens": direct.prompt_tokens,
                "completion_tokens": direct.completion_tokens,
            },
            "cache_assisted": {
                "lookup_latency_ms": lookup_result.lookup_latency_ms,
                "is_hit": decision.is_hit,
                "matched_id": decision.match.id if decision.match else None,
                "negation_blocked": decision.negation_blocked,
                "margin_blocked": decision.margin_blocked,
            },
        }

        if decision.is_hit:
            total_latency = lookup_result.lookup_latency_ms
            log_request(RequestLogRecord(
                cache_hit=True,
                threshold=decision.threshold,
                lookup_latency_ms=lookup_result.lookup_latency_ms,
                total_latency_ms=total_latency,
                query_text=query_text,
                origin="benchmark",
                top_candidate_id=decision.candidates[0].id if decision.candidates else None,
                top_similarity=decision.candidates[0].similarity if decision.candidates else None,
                matched_id=decision.match.id,
                matched_source=decision.match.metadata.get("source"),
                negation_blocked=decision.negation_blocked,
            ))
            cache_assisted_record["cache_assisted"]["total_latency_ms"] = total_latency
            cache_assisted_record["cache_assisted"]["answer"] = decision.match.metadata.get("answer")
            print(f"    cache-assisted: HIT ({decision.match.id}), {total_latency:.1f} ms, no LLM call")
        else:
            miss_answer = llm_service.generate_answer(
                query_text, candidates=decision.candidates, threshold=decision.threshold
            )
            total_latency = lookup_result.lookup_latency_ms + miss_answer.latency_ms
            log_request(RequestLogRecord(
                cache_hit=False,
                threshold=decision.threshold,
                lookup_latency_ms=lookup_result.lookup_latency_ms,
                total_latency_ms=total_latency,
                query_text=query_text,
                origin="benchmark",
                top_candidate_id=decision.candidates[0].id if decision.candidates else None,
                top_similarity=decision.candidates[0].similarity if decision.candidates else None,
                negation_blocked=decision.negation_blocked,
                used_near_miss_context=miss_answer.used_near_miss_context,
                near_miss_id=miss_answer.near_miss_id,
                llm_error=miss_answer.error,
                prompt_tokens=miss_answer.prompt_tokens,
                completion_tokens=miss_answer.completion_tokens,
                llm_latency_ms=miss_answer.latency_ms,
            ))
            cache_assisted_record["cache_assisted"]["total_latency_ms"] = total_latency
            cache_assisted_record["cache_assisted"]["llm_latency_ms"] = miss_answer.latency_ms
            cache_assisted_record["cache_assisted"]["answer"] = miss_answer.answer
            cache_assisted_record["cache_assisted"]["used_near_miss_context"] = miss_answer.used_near_miss_context
            cache_assisted_record["cache_assisted"]["near_miss_id"] = miss_answer.near_miss_id
            cache_assisted_record["cache_assisted"]["error"] = miss_answer.error
            print(
                f"    cache-assisted: MISS, near_miss={miss_answer.used_near_miss_context} "
                f"({miss_answer.near_miss_id}), {total_latency:.1f} ms"
            )

            if miss_answer.used_near_miss_context and near_miss_pairs_done < MAX_NEAR_MISS_PAIRS:
                near_miss_pairs_done += 1
                without_context = llm_service.generate_answer(
                    query_text, candidates=[], threshold=decision.threshold
                )
                log_request(RequestLogRecord(
                    cache_hit=False,
                    threshold=decision.threshold,
                    lookup_latency_ms=0.0,
                    total_latency_ms=without_context.latency_ms,
                    query_text=query_text,
                    origin="benchmark",
                    llm_error=without_context.error,
                    prompt_tokens=without_context.prompt_tokens,
                    completion_tokens=without_context.completion_tokens,
                    llm_latency_ms=without_context.latency_ms,
                    not_stored_reason="near_miss_subtest_without_context",
                ))
                cache_assisted_record["near_miss_subtest"] = {
                    "with_context_answer": miss_answer.answer,
                    "without_context_answer": without_context.answer,
                    "near_miss_id": miss_answer.near_miss_id,
                }
                print(f"    near-miss sub-test pair #{near_miss_pairs_done} recorded")

        results.append(cache_assisted_record)

    OUT_PATH.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print()
    print(f"Done. {len(results)} queries processed, {near_miss_pairs_done} near-miss pairs.")
    print(f"Full results written to: {OUT_PATH}")


if __name__ == "__main__":
    run()
