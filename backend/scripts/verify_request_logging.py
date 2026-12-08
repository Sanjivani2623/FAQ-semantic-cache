"""Task 7b verification: /chat request logging against the REAL embedding
model and ChromaDB index, with a temp log DB (the real log is never touched).

Default mode stubs Gemini (no API call, no cost). With --live, one real
Gemini call is made to confirm provider token capture, plus one raw call
that prints the usage_metadata fields so we can see whether the model
reports separate "thoughts" tokens.

Self-cleaning: temp DB removed; any cache entry this script caused to be
stored is deleted by its ID (other runtime entries are never touched).

Run from backend/:  python scripts\\verify_request_logging.py [--live]
"""
import argparse
import shutil
import statistics
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.database import request_log  # noqa: E402
from app.main import app  # noqa: E402
from app.services import cache_service  # noqa: E402
from app.services.llm_service import LLMAnswer, llm_service  # noqa: E402

HIT_QUERY = "How can I track my order?"  # FAQ-001's exact canonical question
MISS_QUERY = "What is the airspeed velocity of an unladen swallow?"
SENSITIVE_QUERY = "My order OD1234567 has not arrived, where is it?"
SHOW = ["id", "cache_hit", "top_candidate_id", "top_similarity", "matched_id",
        "matched_source", "used_near_miss_context", "prompt_tokens",
        "completion_tokens", "not_stored_reason", "lookup_latency_ms",
        "llm_latency_ms", "total_latency_ms", "query_text"]


def show(row: dict) -> None:
    for k in SHOW:
        v = row[k]
        print(f"    {k:24} {round(v, 4) if isinstance(v, float) else v!r}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    live = parser.parse_args().live

    tmp = Path(tempfile.mkdtemp(prefix="reqlog_verify_"))
    settings.request_log_db_path = str(tmp / "verify.db")
    settings.cache_store_generated = live  # live mode exercises write-back too
    stored_ids: list[str] = []
    print(f"Temp log DB: {settings.request_log_db_path}  (live={live})")

    if not live:
        llm_service.generate_answer = lambda *a, **k: LLMAnswer(
            answer="Stubbed answer for verification only.",
            used_near_miss_context=False, near_miss_id=None, error=None,
            latency_ms=250.0, prompt_tokens=40, completion_tokens=20)

    try:
        client = TestClient(app)
        client.post("/api/v1/chat", json={"query": HIT_QUERY})  # warm-up
        request_log_rows_before = len(request_log.recent())

        hit_lookup_ms = []
        for _ in range(5):
            r = client.post("/api/v1/chat", json={"query": HIT_QUERY}).json()
            hit_lookup_ms.append(r["lookup_latency_ms"])
        sim = r["similarity"]
        print(f"\nReal hit x5 (warm, same query, in-process): "
              f"cache_hit={r['cache_hit']} matched={r['matched_id']} "
              f"sim={'n/a' if sim is None else format(sim, '.4f')}")
        print(f"  lookup_latency_ms median={statistics.median(hit_lookup_ms):.1f} "
              f"min={min(hit_lookup_ms):.1f} max={max(hit_lookup_ms):.1f}")

        miss = client.post("/api/v1/chat", json={"query": MISS_QUERY}).json()
        if miss.get("stored_entry_id"):
            stored_ids.append(miss["stored_entry_id"])
        print(f"\nMiss: cache_hit={miss['cache_hit']} near_miss={miss['near_miss_id']} "
              f"error={miss['error']} not_stored={miss['not_stored_reason']}")

        sens = client.post("/api/v1/chat", json={"query": SENSITIVE_QUERY}).json()
        if sens.get("stored_entry_id"):
            stored_ids.append(sens["stored_entry_id"])

        rows = request_log.recent()
        print(f"\nRows logged after warm-up: {len(rows) - request_log_rows_before}"
              f" (expected 7: 5 hits + 1 miss + 1 sensitive)")
        print("\n  A hit row:")
        show(next(r for r in rows if r["cache_hit"] == 1))
        print("\n  Miss row:")
        show(next(r for r in rows if r["query_text"] == MISS_QUERY))
        print("\n  Sensitive-query row (query_text should be None):")
        show(next(r for r in rows if r["query_text"] is None))

        s = request_log.summary()
        print("\nsummary():")
        for k, v in s.items():
            print(f"    {k:28} {round(v, 3) if isinstance(v, float) else v!r}")

        if live:
            print("\nRaw usage_metadata probe (one extra live call):")
            from google.genai import types
            resp = llm_service._get_client().models.generate_content(
                model=settings.gemini_model_name,
                contents="How do I track my order?",
                config=types.GenerateContentConfig(
                    system_instruction="Answer in 2 sentences.",
                    temperature=0.2, max_output_tokens=200))
            u = resp.usage_metadata
            for f in ("prompt_token_count", "candidates_token_count",
                      "thoughts_token_count", "total_token_count"):
                print(f"    {f:24} {getattr(u, f, None)!r}")
    finally:
        for sid in stored_ids:
            print("Cleanup: delete stored entry", sid,
                  cache_service.delete_runtime_entry(sid))
        shutil.rmtree(tmp, ignore_errors=True)
        print("Temp log DB removed:", not tmp.exists())


if __name__ == "__main__":
    main()
