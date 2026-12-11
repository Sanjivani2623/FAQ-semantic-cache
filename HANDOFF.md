# FAQ Semantic Cache — Session Handoff

**Repo:** `D:\Personal Projects\FAQ-semantic-cache` (GitHub: Sanjivani2623/FAQ-semantic-cache)
**Plan:** Follow `CLAUDE.md` (response format, human-approval rules, Windows-first commands, no scope creep) and `PROJECT_PLAN.md` (3-day MVP + its decision log — the full reasoning behind every judgment call lives there, not here). Use Desktop Commander to act directly on this Windows machine.
**Note:** Treat "3 days" as 3 focused work sessions, not literal calendar days.

## Environment
- Python 3.12.10 (`py -3.12`), venv at `backend\.venv` (`.\.venv\Scripts\Activate.ps1`)
- Set `$env:PYTHONUTF8="1"` before running anything that prints Hindi/Hinglish text
- Node v26.13.1 / npm 11.20.0 present; Git initialized, remote set

## Status: Day 1 + Day 2 backend complete. Day 3 in progress (Steps 1–6 done; Step 7 frontend: scaffold + page 1 Evaluation Lab + page 2 Chat Playground + page 3 Analytics done, page 4 Cache Explorer next).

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
| 7 | Frontend: scaffold `frontend/`, pages in priority order (Evaluation Lab + Chat Playground first, then Analytics, then Cache Explorer) | **IN PROGRESS** — scaffold + page 1 (Evaluation Lab) + page 2 (Chat Playground) DONE and verified; page 3 (Analytics) DONE, verified in the empty state only. Next: page 4 Cache Explorer. |
| 8 | README, architecture diagram, limitations, interview notes, screenshots/demo | pending |

Full per-step reasoning, numbers, and user decisions: `PROJECT_PLAN.md`'s decision log (chronological, one entry per judgment call).

## Uncommitted changes (as of Step 7, after page 3)
Pages 1 and 2 are committed (HEAD `090602e`, "FE page 1,2"). Uncommitted now: page 3 (`frontend/src`: `App.tsx`, `lib/format.ts`, `services/api.ts`, `types/api.ts`, `components/StatCard.tsx`, `components/LatencyChart.tsx`, `pages/Analytics.tsx`), `HANDOFF.md` and `PROJECT_PLAN.md`.
**Real data, not test artifacts — do not clean up:** `backend/data/request_log.db` now has genuine `eval_run id=1`/`id=2` rows plus ~46 real `origin="benchmark"` request-log rows from Step 5. `eval_run id=3`/`id=4` are verification runs of the Evaluation Lab (repetitions 1); `id=2` remains the evidence for the locked 0.87 threshold. Every click on "Run evaluation" adds another `eval_run` row.

## Frontend (Step 7)
- **Run it:** backend from `backend\` with `.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000`; frontend from `frontend\` with `npm run dev`, then open `http://localhost:5173` (not `127.0.0.1`). `npm run build` type-checks and builds. API base URL comes from `VITE_API_BASE_URL` (default `http://localhost:8000`, see `.env.example`).
- **Stack:** Vite 7, plugin-react 5, TypeScript 5.9, React 19, Tailwind v4, Axios, Recharts, and now `react-router-dom` (installed for page 2's two-page nav, `npm install react-router-dom --include=dev`). `lucide-react` is still not installed (add only when an icon actually needs it, with approval).
- **Layout:** `src/types/api.ts` (mirrors backend schemas exactly), `src/services/api.ts` (Axios client + `describeError`), `src/lib/` (`format.ts`, `colors.ts`), `src/components/` (`ThresholdChart`, `ResultsTable`, `ExamplesPanel`, `RunDetails`, `SimilarityGauge`), `src/pages/` (`EvaluationLab.tsx`, `ChatPlayground.tsx`), `src/index.css` (design tokens). `App.tsx` now renders a header nav (`NavLink` to `/` and `/chat`) and `<Routes>`; `main.tsx` wraps `<App />` in `<BrowserRouter>`. Visual design follows `/mnt/skills/public/frontend-design/SKILL.md`: paper `#edf1ee`, ink `#1a2b33`, precision petrol, recall ochre, Newsreader + Public Sans - page 2 reuses the same tokens, no new ones.
- **Page 1, Evaluation Lab: DONE.** Uses `POST /evaluate`, `GET /cache/stats` (server threshold) and `GET /cache/entries?source=faq` (FAQ question text). Gaps by design: no per-threshold latency, no margin-gate value, no past-runs list (no backend endpoint for them).
- **Page 2, Chat Playground: DONE and verified.** `src/pages/ChatPlayground.tsx` + `src/components/SimilarityGauge.tsx`. A textarea (500-char limit, live counter, Enter submits via `form.requestSubmit()`) and "Check cache" button call `POST /cache/lookup` only - no Gemini call, no write-back (a hit logs one request-log row, see below). Shows: cache hit/miss + `lookup_latency_ms`; a reason line built only from real response flags (`matched_id`/`top_similarity` on a hit, `negation_blocked`, `margin_blocked` with `min_top_margin`, or "below threshold" - no computed similarity gap); a 0.70-1.00 similarity gauge with a threshold tick, a good/bad marker at `top_similarity`, and an off-scale `◄` indicator below 0.70; up to 3 candidates (id, question, similarity, source); the cached answer on a hit. On a miss only, an "Ask Gemini (real API call)" button reveals an inline confirmation (names the real Gemini call, the possible real cache/log write, and the 15 req/min free-tier cap) before `POST /chat` is ever called - clicking the button alone makes no network call. After confirming: answer, lookup/LLM/total ms, `used_near_miss_context` (+ id), and `stored_entry_id` or `not_stored_reason`. Empty/loading/error states use `describeError`. No session history, no extras.
  - Backend for page 2 was added just before it (previous session, still uncommitted): `POST /api/v1/cache/lookup` - see `backend/app/schemas/cache.py` (`LookupRequest`/`LookupResponse`/`LookupCandidate`) and `backend/app/api/routes/cache.py`. `/chat` is unchanged. **Changed 2026-12-12 (user-approved):** a lookup HIT now writes one `chat`-origin request-log row (background task via `_write_request_log` imported from `routes/chat.py`, same redaction as `/chat`) so Playground hits reach Analytics; a lookup miss still writes nothing (the follow-up "Ask Gemini" `/chat` logs it), so each question is exactly one row. Tests in `test_cache_lookup_endpoint.py` updated accordingly.
  - **Verified against the real backend, no mocks:** `npm run build` (`tsc --noEmit && vite build`) passes clean. Direct `POST /cache/lookup` calls against the real index confirmed all three required states: a hit ("How can I track my order?" → FAQ-001, 0.970), a margin-blocked miss ("Can I return my order?" → top 0.892 ≥ threshold but `margin_blocked=true`, lead under 0.010), and a plain below-threshold miss ("What is the airspeed velocity of an unladen swallow?" → top 0.842 < 0.87, both flags false). A throwaway headless-Edge run (CDP over native WebSocket/fetch, Node 24, script kept outside the repo in `C:\Temp\dc_screenshot\`, same approach as page 1's verification) drove the real dev server at `localhost:5173/chat`, filled the textarea and submitted for each of the three queries above, and screenshotted each result - all three rendered correctly (hit: green marker near 1.00 and the cached answer; margin-blocked miss: green marker above the threshold tick but the margin reason line and "Ask Gemini" section instead of an answer; plain miss: red marker left of the threshold tick). The "Ask Gemini" button was never clicked in this verification, so no real Gemini call was made and nothing was written to the real cache or request log.
  - Real Gemini / `/chat` itself was **not** exercised in this session (by design - the task forbids it); the confirmation copy and response rendering for that path are implemented but only reachable by a person clicking "Ask Gemini" themselves.
- **Known test failures (pre-existing, not from this work):** 3 tests in `backend/tests/test_source_filter.py` fail on a clean HEAD too (213 passed, 3 failed overall). A cache entry inserted into the throwaway index is not returned by `vector_search_service.search()` right after insert, though raw Chroma queries find it. Cause not found. Details in the PROJECT_PLAN.md decision log. Investigate before Step 8. Not touched in the page-2 session - still 3 known failures, unchanged.
- **Page 3, Analytics: DONE; populated view seen by the user (2026-12-12 screenshot: traffic cards and latency chart rendered with real `chat` rows).** `src/pages/Analytics.tsx` + `src/components/StatCard.tsx`, `LatencyChart.tsx`, route `/analytics`. Uses `GET /analytics/summary` and `GET /cache/stats`. `npm run build` passes; the empty state (`total_requests` 0) was checked by headless-Edge screenshot against the real endpoints. Check traffic, latency and token sections after the first real "Ask Gemini".
- **Page 4, Cache Explorer: DONE and verified (2026-12-12), frontend only.** `src/pages/CacheExplorer.tsx`, route `/cache`, fourth nav link. Uses `GET /cache/entries?source=all`, `GET /cache/stats`, `DELETE /cache/entries/{id}` and `POST /cache/clear` (new helpers `getCacheEntries`, `deleteCacheEntry`, `clearCache` in `services/api.ts`; new `fmtTimestampOrNA` in `lib/format.ts`). Four count cards, source filter (All / Generated / FAQ), browser-side search (id, question, answer, category), table with created/expires in local time and an "Expired" marker, per-row Delete with inline confirm (generated rows only; FAQ rows say "Protected"), and "Clear generated entries" with inline confirm (FAQs kept). `npm run build` passes. Headless-Edge check against the real backend (script `C:\Temp\dc_screenshot\cache.mjs`, outside the repo): 31 rows, filter and search work, both confirms open and were cancelled. **The confirmed Delete and Clear were deliberately not clicked** (they would remove the one real generated entry `CACHE-e4aecbbe361b`); the endpoints are covered by `tests/test_cache_endpoints.py`.
- Analytics page note: the "Expired entries" card is in the Cache content section at the bottom, not the Traffic row. The empty-state text still says "Ask Gemini" generates the first request; a lookup hit now counts too (small copy fix not made).
- **Frontend pages 1-4 are all built.** Remaining before Step 8: the 3 known `test_source_filter.py` failures (see above), then commit (everything from pages 3-4, the lookup-hit logging change and these docs is uncommitted).

## Windows gotchas likely to recur
- `uvicorn.exe` and other pip console-script shims are blocked by Smart App Control — run via `python -m uvicorn ...` instead.
- PowerShell's `curl` alias prompts and parses as HTML — use `curl -UseBasicParsing <url>`.
- Set `$env:PYTHONUTF8="1"` (and `[Console]::OutputEncoding` if needed) before printing Hindi/Devanagari text.
- `python scripts\foo.py` doesn't put `backend/` on `sys.path` — every script under `backend/scripts/` inserts `Path(__file__).resolve().parents[1]` first.
- Chroma's cosine `hnsw:space` returns `distance = 1 - similarity` — always convert before comparing to threshold.
- ChromaDB metadata values can't be `None` — omit the key instead of setting `None`.
- `NODE_ENV=production` in this shell makes `npm install` skip devDependencies — use `npm install --include=dev`.
- Vite's dev server listens on IPv6 `::1` only — open `http://localhost:5173`, not `127.0.0.1`.
- Stopping a background dev server/browser started via a PowerShell wrapper: the wrapper's own PID is not the PID actually holding the port (Stop-Process on the wrapper PID silently no-ops or errors "cannot find process"). Look up the real PID by the port instead (`Get-NetTCPConnection -LocalPort <port> -State Listen | Select OwningProcess`), confirm what it is (`Get-Process -Id <pid>`) if in doubt, then stop that exact PID. Never stop processes by matching on command-line/image-name text - that can hit unrelated processes.
- **Gemini free tier caps at 15 requests/minute** (`gemini-3.5-flash-lite`), rolling window. Any script making >10-12 real Gemini calls should pace itself (~5s between calls) from the start rather than reacting to 429s after the fact.
- Real `chroma_db` files change on mere read (Chroma re-persists its HNSW index) — a raw file hash is not a valid "unmutated" check; use a logical-content hash (ids/documents/metadatas/embeddings) instead.
- `TestClient(app)` without `with` skips the startup event — the embedding model loads lazily (~7s) on the first request; discard a warm-up request before measuring latency through it.
- Tooling: the generic `create_file` tool writes to Claude's sandbox, not this machine — use Desktop Commander's `write_file` with absolute Windows paths for anything in the repo.

## Eval dataset shape
100 queries: positives 30 en / 15 hi / 15 hinglish; negatives 28 en / 8 hi / 4 hinglish; 20 of the 40 negatives carry an `expected_faq_id`. Fields: `query_id, query_text, expected_faq_id, expected_match, category, language`.
