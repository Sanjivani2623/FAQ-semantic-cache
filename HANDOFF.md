# FAQ Semantic Cache — Session Handoff

**Repo:** `D:\Personal Projects\FAQ-semantic-cache` (GitHub: Sanjivani2623/FAQ-semantic-cache)
**Plan:** Follow `CLAUDE.md` (response format, human-approval rules, Windows-first commands, no scope creep) and `PROJECT_PLAN.md` (3-day MVP + its decision log — the full reasoning behind every judgment call lives there, not here). Use Desktop Commander to act directly on this Windows machine.
**Note:** Treat "3 days" as 3 focused work sessions, not literal calendar days.

## Environment
- Python 3.12.10 (`py -3.12`), venv at `backend\.venv` (`.\.venv\Scripts\Activate.ps1`)
- Set `$env:PYTHONUTF8="1"` before running anything that prints Hindi/Hinglish text
- Node v26.13.1 / npm 11.20.0 present; Git initialized, remote set

## Status: Day 1 + Day 2 backend complete. Day 3 in progress (Steps 1–5 done, Step 6 next).

## Stack deviations (full reasoning in PROJECT_PLAN.md's decision log)
- FAISS → ChromaDB (Windows Smart App Control blocked FAISS's native binary)
- Embedding model → `intfloat/multilingual-e5-small` (MiniLM/mpnet gave unusable separation)
- Frontend bundler → Vite 7 + rollup WASM override (same Smart App Control issue blocks native rollup/rolldown binaries)

## Day 1 + Day 2 backend: COMPLETE
All tasks done: embeddings (`encode_passages`/`encode_queries`, e5-small), ChromaDB retrieval,
configurable threshold + negation guard, cache hit/miss + TTL, FastAPI (`/chat`, `/cache/*`,
`/health`, `/analytics/summary`), Gemini integration with near-miss context fallback, SQLite
request logging, full pytest suite passing. Frontend (`frontend/`) not yet started — Day 3 Step 7.

## Key files
- `backend/app/core/config.py` — settings: model name, `similarity_threshold` (0.87, locked), `min_top_margin` (0.010), TTL, Gemini key/model
- `backend/app/services/embedding_service.py` — `encode_passages()` / `encode_queries()`
- `backend/app/services/faq_index_service.py` — builds/manages the persistent ChromaDB "faqs" collection
- `backend/app/services/vector_search.py` — `search()` / `search_timed()`, `source` filter ("faq"/"cache"/None)
- `backend/app/services/cache_service.py` — `evaluate()`/`lookup()`, `decide_hit()` (pure hit/miss rule incl. negation + margin gate), `insert()`/`delete()`/`clear()`/`list_entries()`/`stats()`
- `backend/app/services/negation_guard.py` — `is_negation_mismatch()`, keyword/window-based, English + Hindi/Hinglish
- `backend/app/services/llm_service.py` — `generate_answer()`, near-miss context fallback (`NEAR_MISS_MARGIN = 0.05`)
- `backend/app/services/cache_eligibility.py` — write-back eligibility checks (PII/specificity, default-deny)
- `backend/app/api/routes/` — `chat.py`, `cache.py`, `analytics.py`, `evaluate.py`, `health.py`
- `backend/app/database/` — `connection.py` (schema incl. `eval_run`/`eval_result`), `request_log.py`, `eval_log.py`
- `backend/evaluation/benchmark.py` — `classify_threshold()`, `run_benchmark()` (the 5-threshold engine)
- `backend/scripts/` — `build_faq_index.py`, `run_day3_benchmark.py`, `run_day3_step5_comparison.py`, `run_day3_step5_retry.py`, plus various `verify_*.py` scripts
- `backend/data/faqs.json` (30 approved FAQs), `backend/data/evaluation_queries.json` (100 approved eval queries), `backend/data/chroma_db/` (gitignored, regenerable), `backend/data/dataset_review.xlsx`
- `backend/evaluation/last_run_examples.json`, `last_run_examples_087.json`, `step5_comparison_results.json` — tracked run artifacts (not gitignored, by design — see PROJECT_PLAN.md)
- No scratch/diagnostic files remain in the repo

## Day 3 plan status

| Step | What | Status |
|---|---|---|
| 1 | `source` filter, `search_timed()`, `decide_hit()` pure function | DONE |
| 2 | `benchmark.py` engine + `POST /api/v1/evaluate`, persists to `eval_run`/`eval_result` | DONE |
| 3 | Real 5-threshold benchmark run; human review gate | **DONE — threshold locked at 0.87** (`eval_run id=2`: precision 0.712, recall 0.700, hit rate 59.0%). Borderline labels Q-079/080/081/085: no relabel. |
| 4 | Fixes for the false positives flagged in Step 3 | **DONE** — (a) "no matching FAQ" pattern, (c) Hindi/Hinglish weakness, (d) `NEAR_MISS_MARGIN` overlap: documented as known limitations, no code change. (b) FAQ-018 wrong-topic hits: fixed via `min_top_margin = 0.010` margin gate. |
| 5 | Direct-LLM vs cache-assisted comparison, real Gemini calls | **DONE** — n=20 stratified sample, sequential calls, user-approved. Cache hits ~46x faster than direct LLM (52ms vs 2,404ms avg), 50% of sample avoided an LLM call, ~177 tokens/avoided-call measured. Near-miss context sub-test (4 pairs): helped in 1-2, never hurt. Full numbers in PROJECT_PLAN.md decision log; raw data in `step5_comparison_results.json`. |
| 6 | TTL/invalidation + negation test audit; fill gaps only | **DONE** — audit found 4 gaps (user-approved), all fixed. 1-2: negation-guard spelling coverage and negated stored questions. 3: `build()` now deletes FAQ IDs removed from `faqs.json`. 4: expired entries excluded inside the Chroma query (`include_expired=False`), and the margin gate sees the wider live candidate list. 15 new tests, 209/209 passing. Details in PROJECT_PLAN.md decision log. |
| 7 | Frontend: scaffold `frontend/`, pages in priority order (Evaluation Lab + Chat Playground first, then Analytics, then Cache Explorer) | pending |
| 8 | README, architecture diagram, limitations, interview notes, screenshots/demo | pending |

Full per-step reasoning, numbers, and user decisions: `PROJECT_PLAN.md`'s decision log (chronological, one entry per judgment call).

## Uncommitted Day 3 changes (as of end of Step 6)
Modified: `PROJECT_PLAN.md`, `backend/app/services/vector_search.py`, `backend/app/services/cache_service.py`, `backend/app/services/faq_index_service.py`, `backend/app/services/negation_guard.py`, `backend/app/database/connection.py`, `backend/app/main.py`, `backend/tests/test_negation_guard.py`, `backend/tests/test_search_timed.py`, this file.
New/untracked: `backend/tests/test_step6_gaps.py`, `backend/app/database/eval_log.py`, `backend/app/schemas/evaluate.py`, `backend/app/api/routes/evaluate.py`, `backend/evaluation/benchmark.py`, `backend/scripts/run_day3_benchmark.py`, `backend/scripts/run_day3_step5_comparison.py`, `backend/scripts/run_day3_step5_retry.py`, run-artifact JSONs, and the Day 3 test files (`test_source_filter.py`, `test_search_timed.py`, `test_decide_hit.py`, `test_benchmark_*.py`, `test_eval_log.py`, `test_evaluate_endpoint.py`, `test_margin_gate.py`).
**Real data, not test artifacts — do not clean up:** `backend/data/request_log.db` now has genuine `eval_run id=1`/`id=2` rows plus ~46 real `origin="benchmark"` request-log rows from Step 5.

## Windows gotchas likely to recur
- `uvicorn.exe` and other pip console-script shims are blocked by Smart App Control — run via `python -m uvicorn ...` instead.
- PowerShell's `curl` alias prompts and parses as HTML — use `curl -UseBasicParsing <url>`.
- Set `$env:PYTHONUTF8="1"` (and `[Console]::OutputEncoding` if needed) before printing Hindi/Devanagari text.
- `python scripts\foo.py` doesn't put `backend/` on `sys.path` — every script under `backend/scripts/` inserts `Path(__file__).resolve().parents[1]` first.
- Chroma's cosine `hnsw:space` returns `distance = 1 - similarity` — always convert before comparing to threshold.
- ChromaDB metadata values can't be `None` — omit the key instead of setting `None`.
- `NODE_ENV=production` in this shell makes `npm install` skip devDependencies — use `npm install --include=dev`.
- Vite's dev server listens on IPv6 `::1` only — open `http://localhost:5173`, not `127.0.0.1`.
- **Gemini free tier caps at 15 requests/minute** (`gemini-3.5-flash-lite`), rolling window. Any script making >10-12 real Gemini calls should pace itself (~5s between calls) from the start rather than reacting to 429s after the fact.
- Real `chroma_db` files change on mere read (Chroma re-persists its HNSW index) — a raw file hash is not a valid "unmutated" check; use a logical-content hash (ids/documents/metadatas/embeddings) instead.
- `TestClient(app)` without `with` skips the startup event — the embedding model loads lazily (~7s) on the first request; discard a warm-up request before measuring latency through it.
- Tooling: the generic `create_file` tool writes to Claude's sandbox, not this machine — use Desktop Commander's `write_file` with absolute Windows paths for anything in the repo.

## Eval dataset shape
100 queries: positives 30 en / 15 hi / 15 hinglish; negatives 28 en / 8 hi / 4 hinglish; 20 of the 40 negatives carry an `expected_faq_id`. Fields: `query_id, query_text, expected_faq_id, expected_match, category, language`.
