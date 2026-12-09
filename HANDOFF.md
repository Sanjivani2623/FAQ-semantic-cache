# FAQ Semantic Cache — Session Handoff

**Repo:** `D:\Personal Projects\FAQ-semantic-cache` (GitHub: Sanjivani2623/FAQ-semantic-cache)
**Plan:** Follow `CLAUDE.md` (response format, human-approval rules, Windows-first commands, no scope creep) and `PROJECT_PLAN.md` (3-day MVP: multilingual FAQ semantic cache + Gemini fallback, FastAPI backend, React frontend, benchmarked across thresholds). Use Desktop Commander to act directly on this Windows machine — run commands and verify results yourself, don't just print them for the user to run.
**Note:** Treat "3 days" as 3 focused work sessions, not literal calendar days.

## Environment (done)
- Python 3.12.10 installed via `winget install Python.Python.3.12` (coexists with system Python 3.15.2 — always use 3.12 for this project)
- Venv at `backend\.venv`, created with `py -3.12 -m venv backend\.venv`
- Activate: `.\backend\.venv\Scripts\Activate.ps1`
- Node v26.13.1 / npm 11.20.0 already present for Day 2
- Git already initialized; remote already set to the GitHub repo

## Stack deviation #1 — FAISS → ChromaDB (APPROVED, done)
Windows Smart App Control blocked `faiss-cpu`'s native binary (confirmed via `VerifiedAndReputablePolicyState=1`, enforced). ChromaDB tested working (import + real add/query). Documented in `PROJECT_PLAN.md`'s "Decision log" and `CLAUDE.md`'s guardrails. `chromadb==1.5.9` is installed and in `requirements.txt`.

## Stack deviation #2 — Embedding model: MiniLM → e5-small (APPROVED, done)
- `intfloat/multilingual-e5-small` is the committed model: positives cluster 0.82–0.95, negatives cluster 0.74–0.90.
- Fully implemented in `backend/app/services/embedding_service.py` with two methods — `encode_passages()` ("passage: " prefix, for FAQ/document text) and `encode_queries()` ("query: " prefix, for incoming user questions) — never a single generic `encode()`.
- **Provisional threshold = 0.87**, in `backend/app/core/config.py`. Day 3's formal five-threshold benchmark (with real latency numbers) still makes the final call — do not treat 0.87 as locked in.
- Full reasoning in `PROJECT_PLAN.md`'s decision log.

## Planned (not yet built) — near-miss context-assisted fallback, Day 2
While testing Task 9, a real eval query ("Who delivers faster, you or other apps?") scored just above threshold against FAQ-026 but was correctly labelled negative (the FAQ answer can't address a competitor comparison). No dataset change was made — the label stays negative. Instead, the plan is: on a cache miss, `cache_service.ThresholdDecision` already retains the full ranked candidate list (not just pass/fail), so Day 2's Gemini service can check for a near-miss candidate and use its answer as context for a hedged reply ("I don't have that specific comparison, but we usually deliver in X minutes"). This is a prompt-construction detail for Day 2, not new infrastructure. Full writeup in `PROJECT_PLAN.md`'s decision log.

## Day 1 task checklist
| # | Task | Status |
|---|---|---|
| 1 | Repo + Python env | ✅ Done |
| 2 | Install + verify dependencies | ✅ Done |
| 3 | Draft 30 FAQs + 100 eval queries | ✅ Done, approved by user via batch review |
| 4 | Review dataset with user | ✅ Done (folded into task 3's batch-by-batch review) |
| 5 | Load embedding model | ✅ Done — e5-small loads correctly, both encode paths verified |
| 6 | Generate + normalize embeddings for FAQ corpus | ✅ Done (merged with Task 7, see below) |
| 7 | Build ChromaDB collection | ✅ Done — persistent collection "faqs" at `backend/data/chroma_db/`, 30/30 records, cosine space |
| 8 | Top-3 similarity retrieval | ✅ Done — `vector_search_service.search()`, see findings below |
| 9 | Configurable threshold logic | ✅ Done — `cache_service.evaluate()`, provisional 0.87, see findings below |
| 10 | Cache hit/miss behaviour | ✅ Done — insert/delete/clear + TTL/expiry filtering + timed `lookup()`, see below |
| 11 | Negation guard | ✅ Done — `negation_guard.is_negation_mismatch()`, wired into `cache_service.evaluate()`; see findings below |
| 12 | Test paraphrases/negatives/unrelated | ✅ Done — full 100-query diagnostic run + 20 curated pytest regression tests, see findings below |

## Key files
- `backend/app/core/config.py` — pydantic-settings config: model name, threshold (0.87, provisional), TTL, Gemini key
- `backend/app/services/embedding_service.py` — embedding singleton, `encode_passages()` / `encode_queries()` (e5-small, prefix-aware)
- `backend/app/services/faq_index_service.py` — builds/manages the persistent ChromaDB "faqs" collection (`build()`, `get_collection()`, `count()`); tags FAQ metadata with `source: "faq"` so cache_service.clear() can protect it; Tasks 6+7
- `backend/app/services/vector_search.py` — `vector_search_service.search(query_text, top_k=3)` → list of `SearchResult(id, similarity, document, metadata)`; policy-free, no threshold/hit-miss logic; Task 8
- `backend/app/services/cache_service.py` — `evaluate()`/`lookup()` (threshold validation + expiry filtering + timed wrapper + Task 11's negation guard), `insert()`, `delete()`, `clear(include_faqs=False)`; Tasks 9+10+11. Also `delete_runtime_entry()`, `list_entries(source=None)`, `stats()` for the Day 2 Task 6 HTTP layer (`app/api/routes/cache.py`).
- `backend/app/services/negation_guard.py` — Task 11: `is_negation_mismatch(query_text, matched_document)`, keyword/window-based, scoped to cancel/return intents only (English + Hindi/Hinglish negation markers). Only vetoes a threshold-passing candidate, never creates a hit. Full documented limitations in the module docstring.
- `backend/scripts/verify_negation_guard.py` — Task 11 verification against real eval queries + plan's own worked examples
- `backend/scripts/build_faq_index.py` — rebuilds the FAQ index from `faqs.json` (safe to re-run, uses upsert)
- `backend/scripts/verify_top3_retrieval.py` — Task 8 verification against real eval queries
- `backend/scripts/verify_threshold.py` — Task 9 verification against real eval queries
- `backend/scripts/verify_cache_ops.py` — Task 10 verification (insert/expiry/delete/clear); self-cleaning, restores chroma_db/ to 30-FAQ state regardless of outcome
- `backend/scripts/run_eval_diagnostic.py` — Task 12: runs the full 100-query evaluation_queries.json through `cache_service.evaluate()` at the current config and buckets correct/false-positive/false-negative outcomes with reasons, for human review (NOT Day 3's formal 5-threshold benchmark - see findings below)
- `backend/tests/conftest.py` — pytest fixture: loads the embedding model once per test session
- `backend/tests/test_negation_guard.py` — Task 11/12: 8 fast unit tests directly on `negation_guard.is_negation_mismatch()`, no model/DB needed
- `backend/tests/test_cache_service_core.py` — Task 12: 12 integration tests against the real model + ChromaDB index, scoped deliberately to behavior CONFIRMED STABLE by the diagnostic run (see findings below) so the suite doesn't flap when Day 3 changes the threshold
- `backend/app/api/routes/cache.py` / `backend/app/schemas/cache.py` — Day 2 Task 6: the four cache management endpoints (delete/clear/entries/stats) and their request/response schemas
- `backend/scripts/verify_cache_endpoints.py` — Day 2 Task 6 verification (TestClient, no Gemini call, self-cleaning); covers all four endpoints incl. an already-expired entry case
- `backend/app/database/connection.py` / `backend/app/database/request_log.py` — Day 2 Task 7: SQLite request/performance log (`log_request()`, `summary()`, `recent()`); see "Day 2 Task 7 notes". `backend/data/request_log.db` is gitignored runtime data.
- `backend/scripts/verify_request_log_db.py`, `backend/scripts/verify_request_logging.py [--live]` — Task 7 verification scripts (self-cleaning; `--live` makes real Gemini calls)
- `backend/tests/test_request_log.py`, `backend/tests/test_chat_request_logging.py` — Task 7 tests (temp DB, stubbed lookup/LLM, no network)
- `backend/tests/test_health_endpoint.py`, `backend/tests/test_chat_endpoint.py`, `backend/tests/test_cache_endpoints.py` — Task 8 API tests (see "Day 2 Task 8 notes"; the cache one uses the temp-index fixture `isolated_faq_index` from `conftest.py`)
- `backend/data/faqs.json` — 30 approved FAQs (Blinkit-style quick-commerce, 6 categories × 5)
- `backend/data/evaluation_queries.json` — 100 approved eval queries (60 positive incl. Hindi/Hinglish, 40 negatives: negation, contradictory-intent, unrelated)
- `backend/data/chroma_db/` — persistent ChromaDB store (gitignored, regenerable via `build_faq_index.py`)
- `backend/data/dataset_review.xlsx` — human-readable spreadsheet of both datasets (regenerate via `export_to_xlsx.py` after any JSON edit)
- `backend/requirements.txt` — pinned deps
- `backend/.env` / `.env.example` — config (Gemini key not yet filled in — not needed until Day 2)
- No scratch/diagnostic files remain — temp probe scripts created during this session were deleted after use

## Findings flagged for the user during Tasks 8–9 (not yet resolved, tracked here)
1. **Hinglish/Hindi retrieval mismatch (Task 8, broadened by Task 12's full run):** originally just Q-004 ("Order ka status kya kya hota hai..."). Task 12's full 100-query run found 5 more wrong-top-candidate cases, 5 of 7 in Hindi/Hinglish (Q-014, Q-024, Q-028, Q-052, Q-060) — this now looks like a real pattern (e5-small code-mixed/Hindi retrieval weakness), not an isolated case. Still not investigated or fixed — candidate topic for Day 3's full evaluation.
2. **Negation gap (confirmed expected, not a bug):** queries like "How can I NOT cancel my order?" / "I cannot cancel my order, why?" score 0.91+ against FAQ-006 ("Can I cancel my order?") — well above the 0.87 threshold — and are NOT caught by threshold logic alone. This is exactly why Task 11's negation guard exists; nothing to fix at the retrieval/threshold layer.
3. **FAQ-026 near-miss (resolved — see "Planned" section above):** user decided to keep the negative label as-is and defer a context-assisted fallback reply to Day 2's LLM service, rather than relabeling the dataset or changing Day 1 threshold behaviour.
4. **FAQ-018 wrong-topic false positive (Task 11, flagged for Day 3, not fixed):** `"I cannot return my order."` retrieves FAQ-018 (a missing-item refund FAQ, not a return FAQ) as top-1 at 0.8723 similarity and is served as a cache hit — wrong topic entirely, not just a negation issue. The negation guard can't catch this: it only vetoes when the *matched document's own text* contains "cancel"/"return", and FAQ-018 contains neither. This is a retrieval-quality problem upstream of both the threshold and the guard. Discussed with user: not in scope for Task 11 (adding a negation guard ≠ fixing retrieval), Day 2's near-miss fallback doesn't cover it either (that only fires on a miss, this is a hit), and Day 3's threshold sweep might incidentally suppress this one instance at a higher threshold but wouldn't fix the underlying cause. Decision: log it now, let Task 12's full-dataset run show whether it's a one-off or a pattern, revisit with real numbers on Day 3.

## Task 12 findings: full 100-query diagnostic run (`scripts/run_eval_diagnostic.py`, threshold=0.87 + negation guard, as the app stands today)
**Correct positive: 42/60. Correct negative: 29/40. (71/100 overall.)** This is NOT Day 3's formal benchmark — it's a single pass at the current provisional config, to ground Task 12's "repeatable tests" in real results instead of assumptions. Discussed with user; nothing was changed (no threshold tuning, no relabeling, no guard-scope expansion) per CLAUDE.md's scope-creep and human-judgement rules. Full categorized breakdown (for Day 3):

- **False positives (11), three distinct causes:**
  (a) Q-078 — already-known FAQ-026 near-miss (see finding #3), currently live as a wrong hit until Day 2's fallback exists.
  (b) Q-076/Q-077/Q-082 — same *shape* as (a): a question with no real matching FAQ ("cancel my refund/return request", "change delivery address") gets served an unrelated FAQ purely on word overlap (e.g. "cancel"). Same likely remedy as the FAQ-026 case, not negation-guard territory.
  (c) Q-062, Q-070, Q-079, Q-080, Q-081, Q-084, Q-085 — dataset-designed hard negatives (similar wording, different real intent) scoring above 0.87. This is the ~30% false-positive rate the decision log already predicted for threshold 0.87 — expected, not a bug. Day 3's threshold sweep is the intended lever here, with the recall/precision trade-off that implies.
- **False negatives (18), two distinct causes:**
  (a) 10 cases where retrieval found the *correct* FAQ but scored under 0.87 (e.g. Q-003 at 0.8492, Q-018 at 0.8448) — pure threshold-tuning territory, Day 3's job.
  (b) 7 cases where retrieval returned the *wrong* FAQ as top-1 — see finding #1 (Hindi/Hinglish pattern) above; not threshold-fixable.
- One confirmed positive: Q-028 (Hinglish, "return nahi ho sakte") shows the negation guard's Hindi/Hinglish marker list correctly catching romanized negation (`negation_blocked=True`), even though retrieval itself picked the wrong FAQ there — the two problems are independent and the guard is working correctly on its own terms.

User asked whether this is a dataset-size issue. Answer discussed and agreed: partly (cancellation-nuance density across 5 near-duplicate FAQs, and the 0.87 threshold itself was only calibrated on a "quick diagnostic sweep" not the full 100), but NOT for the Hindi/Hinglish retrieval weakness (model capability, not data volume) or the hard-negative false positives (embedding similarity genuinely can't distinguish close-wording/different-intent pairs regardless of corpus size — needs a different mechanism or an accepted precision/recall trade-off, not more FAQs).

**Resulting test strategy:** `tests/test_cache_service_core.py`'s 12 integration tests assert ONLY on behavior confirmed stable by this diagnostic run (clear positives, the plan's own negation examples, clear unrelated/contradictory misses) — deliberately excluding every case in the false-positive/false-negative lists above, so the suite won't flap when Day 3 changes the threshold. All 20 tests (8 unit + 12 integration) currently pass.

## Day 2 Backend Task 3 finding: near-miss margin overlaps the negative-score range (flagged, not fixed)

`llm_service.py`'s `NEAR_MISS_MARGIN = 0.05` means a miss is treated as a "near miss" (its top candidate's answer passed to Gemini as hedge context) whenever that candidate scores in `[threshold - 0.05, threshold)` — currently `[0.82, 0.87)`.

Verified live:
- **Genuine near-miss works correctly:** Q-003 ("What do order status labels like 'packed' or 'out for delivery' mean?", the documented 0.8492-vs-FAQ-002 false negative) → `used_near_miss_context: true`, `near_miss_id: "FAQ-002"`, Gemini gave a correct, on-topic hedged answer.
- **But so does a totally unrelated query:** "What is the airspeed velocity of an unladen swallow?" scored 0.8420 against FAQ-026 ("How fast is delivery?") — inside the same `[0.82, 0.87)` band, purely by coincidence (general English-question tone, not topical relevance) — and the API response reported `used_near_miss_context: true, near_miss_id: "FAQ-026"` for it too.

Root cause: `PROJECT_PLAN.md`'s own Day 1 decision log already documented that negative (should-not-match) pairs for e5-small cluster **0.74–0.90** — a range that almost entirely swallows the 0.82–0.87 near-miss band. So with the current margin, most genuine misses will register as "near misses," not just FAQ-026-shaped ones.

**This is not an answer-quality bug** — `_SYSTEM_INSTRUCTION` already tells Gemini to use near-miss context "only if genuinely relevant," and it correctly ignored the irrelevant FAQ-026 context in the swallow example, giving a clean decline. The practical effect is limited to `used_near_miss_context`/`near_miss_id` in the API response being a noisy, not-very-selective signal (relevant to the frontend/Evaluation Lab later, not to answer quality today).

**Decision (user's call, discussed explicitly):** left as-is for this session, not tuned. Treated the same way as the Hindi/Hinglish retrieval pattern and the hard-negative false positives above — a known limitation flagged for Day 3's formal benchmark, where real precision/recall numbers across the five candidate thresholds can inform whether/how to retune `NEAR_MISS_MARGIN` (or whether margin-tuning alone can even fix it, given the scores are this overlapped - same caveat as the hard-negative false positives already logged above). Do not silently shrink this value without re-confirming the FAQ-026 and Q-003 cases still work afterward.

## Day 1 complete; Day 2 backend in progress

Day 1's deliverable ("a working Python semantic cache with repeatable tests") is done: embeddings, ChromaDB retrieval, configurable threshold, cache hit/miss + TTL, negation guard, and a passing pytest suite.

### Day 2 backend task checklist
| # | Task | Status |
|---|---|---|
| 1 | Create the FastAPI app | ✅ Done — `app/main.py` (app instance, CORS for the future Vite frontend, startup event that warms the embedding model + opens the ChromaDB collection), `app/api/routes/health.py` (`GET /api/v1/health`). Verified: `python -m uvicorn app.main:app --reload` + `curl -UseBasicParsing http://127.0.0.1:8000/api/v1/health` → `{"status":"ok"}`, HTTP 200. |
| 2 | Implement the chat endpoint | ✅ Done — `app/schemas/chat.py` (`ChatRequest`/`ChatResponse`), `app/api/routes/chat.py` (`POST /api/v1/chat`), wired to `cache_service.lookup()`. Hit path returns `answer`/`similarity`/`matched_id`/`category`; miss path returns `cache_hit: false` with `answer: null` (no LLM call yet — Task 3). Verified live: paraphrase of FAQ-001 → hit, similarity ~0.97, correct answer/category; an unrelated nonsense question → clean miss, `answer: null`. |
| 3 | Integrate Gemini | ✅ Done — `app/services/llm_service.py` (`LLMService.generate_answer()`), model `gemini-3.5-flash-lite` (confirmed live — `gemini-2.5-flash` and `gemini-2.0-flash` are both retired for new users as of this session). Includes the near-miss context-assisted fallback (`NEAR_MISS_MARGIN = 0.05`, provisional). Wired into `app/api/routes/chat.py`'s miss path — folds in Task 4 ("call Gemini only on cache misses") since that's needed to test this end-to-end; see findings below for a margin-overlap issue found during verification and deliberately left unresolved (user's call). |
| 4 | Call Gemini only on cache misses | ✅ Done — folded into Task 3 above, same commit/session. |
| 5 | Store only eligible generated responses | ✅ Done — `app/services/cache_eligibility.py` (`check_eligibility()`, default-deny), wired into `app/api/routes/chat.py`'s miss path; `cache_store_generated` setting added to `config.py`. Verified end-to-end this session (see findings below). |
| 6 | TTL and invalidation (endpoints) | ✅ Done — `app/api/routes/cache.py` (`DELETE /api/v1/cache/entries/{id}`, `POST /api/v1/cache/clear`, `GET /api/v1/cache/entries`, `GET /api/v1/cache/stats`), `app/schemas/cache.py`, `cache_service.delete_runtime_entry()` / `list_entries()` / `stats()`. **User-approved design:** FAQ entries are protected — deleting an FAQ ID returns 403, unknown ID 404; clear removes generated entries only (never FAQs, `include_faqs` not exposed over HTTP). `GET /cache/entries` takes `source=all\|cache\|faq` (default `all`); `GET /cache/stats` reports `total_entries`/`faq_entries`/`generated_entries`/`expired_entries`/`similarity_threshold`/`cache_ttl_seconds` — both read-only, derived from the live ChromaDB collection, no new state. Expired generated entries are included in listings/counts with an `expired: true` flag (for visibility in the Cache Explorer) but — per `cache_service.evaluate()` — can never be served as a cache hit. Existing `cache_service.delete()` left unchanged. Verified via `scripts/verify_cache_endpoints.py` (TestClient, self-cleaning; now covers all four endpoints, including an expired-entry case) + full pytest suite (49 passed). Task 6 is now fully complete against the plan's endpoint table. |
| 7 | SQLite request/performance logging | ✅ Done (7a + 7b + 7c), verified. 7a: `app/database/connection.py` + `request_log.py` (schema, `log_request()`, `summary()`, `recent()`). 7b: `/chat` logs every hit and miss via a background task; token capture in `llm_service`; query-text redaction (option B). 7c: read-only `GET /api/v1/analytics/summary` (`app/api/routes/analytics.py`, `app/schemas/analytics.py`) exposing `summary()`. Full design/decisions in "Day 2 Task 7 notes" below. Full suite: 92 passed. |
| 8 | API tests | ✅ Done (8a + 8b), verified — see "Day 2 Task 8 notes" below. Every endpoint that exists now has pytest coverage (`/evaluate` from the plan's table is Day 3). Also fixed two `/chat` input-validation gaps found by the audit. Full suite: 141 passed. |

**Day 2 backend checklist (Tasks 1–8) is complete.** **Next step for next session:** Day 3 per `PROJECT_PLAN.md` (including the plan's `POST /api/v1/evaluate` endpoint, which does not exist yet). Read the Day 3 section and propose a plan before starting; wait for user confirmation, per `CLAUDE.md`. Day 2 Tasks 7-8 were committed in `40197c2`. **Day 3 is in progress: see "Day 3 progress" at the end of this file.**

## Day 2 Task 8 notes: API tests

**Coverage by endpoint (all pytest, none rely on a script):** `GET /health` → `tests/test_health_endpoint.py` (4); `POST /chat` → `tests/test_chat_endpoint.py` (response contract on hit/miss, field set frozen for the frontend's TS types, Gemini never called on a hit, LLM-error fallback never cached, near-miss reporting, write-back rules incl. store-disabled / specifics-bearing query / insert failure, request validation) plus `tests/test_chat_request_logging.py` (what lands in the SQLite log); `GET /analytics/summary` → `tests/test_analytics_endpoint.py` (7); the four `/cache/*` endpoints → `tests/test_cache_endpoints.py` (18, incl. an end-to-end "miss → stored → same question hits → delete → misses again" test using the real embedding model + real ChromaDB with only Gemini stubbed).

**Test isolation (important for anyone adding tests):**
- `conftest.py` has an autouse fixture pointing the SQLite request log at a per-test temp file for EVERY test, so no test can write to the real `backend/data/request_log.db`.
- `conftest.py` has a module-scoped `isolated_faq_index` fixture: builds the 30 real FAQs into a throwaway ChromaDB in a temp dir and swaps it in by rebinding `faq_index_service._CHROMA_DIR` + resetting the singleton's cached `_client`/`_collection` (restored on teardown; no app-code change). Needed because the cache tests insert/delete/**clear**, and clear would wipe the developer's real generated entries. `test_cache_endpoints.py` also asserts the active dir is not `chroma_db` before any `clear()` runs.
- Verified: SHA-256 of every file in `data/chroma_db` was byte-identical before/after running the whole cache-endpoint test file.
- Tests that only read the real index (`test_cache_service_core.py`) are unaffected and still use it.

**Validation fix (user-approved: "fix whatever has to be fixed"):** `ChatRequest.query` now rejects whitespace-only strings and anything over `MAX_QUERY_CHARS = 500` (both → HTTP 422); previously `"   "` passed `min_length=1` and there was no length cap, so unbounded input reached the embedding model and Gemini. The value is NOT stripped — the response still echoes exactly what was sent. 500 was my choice (matches the request log's truncation cap; support questions are short) — a single constant in `app/schemas/chat.py` if it should change. **Frontend implication (Day 3 Chat Playground):** cap the input at 500 chars and handle a 422 from `/chat`. Done test-first: the new rejection tests were run against the old schema and failed, then passed after the fix.

**Mutation-checked:** temporarily broke `chat.py` (store-disabled check, LLM-error fallback, answer stripping) and `routes/cache.py` (FAQ-delete protection, source filter); the corresponding tests failed (3 and 5 respectively) and both files were restored byte-identical (hash-verified). This confirms the tests can fail, not just pass.

**Left in place deliberately:** `scripts/verify_cache_endpoints.py` — now redundant with `test_cache_endpoints.py` (but unlike it, it targets the real dev index and ends with `cache_service.clear()`, which deletes all generated entries there). Safe to delete if the user wants; not deleted without asking.

**Not done / known gaps:** no test hits real Gemini or a live uvicorn server (verified manually in Tasks 3/5/7c). `/evaluate` does not exist yet. The two pre-existing `on_event` deprecation warnings (Task 1's startup hook) are untouched.

## Day 2 Task 7 notes: SQLite request/performance logging (design approved by user before coding)

**Design (user-approved):**
- stdlib `sqlite3`, no ORM, no new dependency. One table, `request_log` (20 data columns + id): `created_at`, `origin` (default `'chat'`), `query_text`, `cache_hit`, `threshold`, `top_candidate_id`, `top_similarity` (logged even on misses, for Day 3 near-miss/threshold analysis), `matched_id`, `matched_source` (`'faq'`/`'cache'`), `negation_blocked`, `used_near_miss_context`, `near_miss_id`, `llm_error`, `prompt_tokens`, `completion_tokens`, `stored_entry_id`, `not_stored_reason`, `lookup_latency_ms`, `llm_latency_ms`, `total_latency_ms`. Not logged: answer text (lives in the cache), language (`detect_language` calls Hinglish "en" — misleading).
- File: `backend/data/request_log.db` (setting `request_log_db_path` / env `REQUEST_LOG_DB_PATH`; relative paths resolve against `backend/`, not CWD). Gitignored incl. `-wal`/`-shm` (verified with `git check-ignore`). WAL mode, one short-lived connection per call (sync endpoints run in a threadpool), schema created lazily on first use (works even when TestClient skips startup events), `PRAGMA user_version = 1`.
- **Query-text redaction = option B (user's choice):** `query_text` is stored verbatim (truncated to 500 chars) unless `cache_eligibility.query_sensitivity_kind()` (same PII/specificity regexes the cache uses) flags it, in which case `query_text` is NULL but the metrics row is still written. Best-effort only: regex-based, **no personal-name detection** — README must say "best-effort redaction", not "no PII logged".
- **Write is a FastAPI `BackgroundTasks` job** (after the response is sent). User-approved after measuring ~5.1 ms median per write (200 writes, p95 6.1 ms, one machine). `log_request()` never raises; a logging failure cannot affect `/chat`. Log-write time is not part of reported `total_latency_ms`.
- Derived, not stored: LLM calls made = rows with `llm_latency_ms IS NOT NULL` (errored calls count); LLM calls avoided = cache hits (plan's definition: each hit would otherwise cause one call); store time = total − lookup − llm.
- `summary(origin="chat", since=None)`: totals, hit rate (None if no requests), LLM calls made/avoided, avg/P95 total latency (**nearest-rank** P95, computed in Python), avg lookup/LLM/hit/miss latency, token sums over rows that have provider data + `requests_with_token_data`. No token-*savings* estimate exists yet; Day 3 must label any such number as an estimate.
- **`origin` column:** only `/chat` writes rows today (`'chat'`). Day 3's evaluate/benchmark runs must tag their rows (`'eval'`/`'benchmark'`) so the dashboard's hit rate isn't skewed; `summary()` filters to `'chat'` by default.

**Token capture (7b):** `llm_service.LLMAnswer` gained `prompt_tokens`/`completion_tokens` from `usage_metadata.prompt_token_count` / `candidates_token_count` (provider-reported, never estimated; None on errors). Live check (3 Gemini calls, user-approved): two real `/chat` misses logged 248/33 and 286/55; a raw probe showed `thoughts_token_count = None` and `total_token_count == prompt + candidates` (15 + 42 = 57), so `completion_tokens` is faithful for `gemini-3.5-flash-lite` **as of one short probe** — re-check that invariant before publishing any token claim if the model or thinking config changes.

**Known limitations / flagged for Day 3 (not fixed):**
- `lookup_latency_ms` bundles embedding + vector search + threshold. CLAUDE.md wants embedding vs lookup separated for the benchmark; splitting means refactoring `cache_service`/`vector_search` (working code), deliberately not done in Task 7.
- Indicative observations only — NOT benchmark results, do not publish: warm in-process hit lookup median ~40–44 ms (5 requests per run, 2 runs, one machine); two live Gemini misses took 8.1 s and 8.5 s. `scripts/verify_request_logging.py`'s `summary()` output includes a cold warm-up request (~7 s model load, since TestClient skips the startup warm-up), so its average/P95 figures are an artifact, not performance data.
- `/chat` still sends the raw user query to Gemini (pre-existing behaviour, unrelated to the log) — relevant if the README makes privacy claims.

**Task 7 files:** `app/database/connection.py`, `app/database/request_log.py`, `app/api/routes/chat.py` (logging via background task), `app/services/llm_service.py` (token fields), `app/services/cache_eligibility.py` (`query_sensitivity_kind()`), `app/core/config.py` + `.env.example` (`request_log_db_path`), `.gitignore`; tests `tests/test_request_log.py` (13, temp DB) and `tests/test_chat_request_logging.py` (23, stubbed lookup/LLM); scripts `scripts/verify_request_log_db.py` (real default path + write cost, self-cleaning) and `scripts/verify_request_logging.py [--live]` (real model/index, temp log DB, `--live` makes real Gemini calls). Full suite: **85 passed** after 7a+7b.

**7c (done, user-approved):** read-only `GET /api/v1/analytics/summary` returns `summary()` as-is (origin fixed to `chat`, no query params), validated by `AnalyticsSummaryResponse`. Separate from `/cache/stats` (cache contents vs. traffic); outside the plan's original endpoint table, approved explicitly by the user. Empty log returns nulls (not zeros) for rates/averages/percentiles. A DB read failure returns HTTP 503 "Request log is unavailable." (unlike `log_request()`, which swallows errors — a failed read should not masquerade as zero traffic). Rows are written after the chat response, so a summary fetched in the same instant may not yet include that request. Verified: `tests/test_analytics_endpoint.py` (7 tests) and a real-uvicorn smoke test (empty log → nulls; 3 real FAQ-001 hits via `/chat` → `total_requests: 3, hit_rate: 1.0, llm_calls_avoided: 3`; smoke-test DB deleted afterwards). Full suite: **92 passed**. Tests added in 7c: `tests/test_analytics_endpoint.py`.

## Windows-specific gotchas hit this session (useful for next session)
- **`uvicorn.exe` (and likely other pip console-script `.exe` shims) blocked by Windows Smart App Control**, same root cause as the Day 1 FAISS block — PowerShell error: `Program 'uvicorn.exe' failed to run: An Application Control policy has blocked this file`. Fix: invoke via the trusted `python.exe` as a module instead of the generated exe shim: `python -m uvicorn app.main:app --reload`. Use `python -m <tool>` for any other console-script executable in this venv that hits the same block.
- PowerShell's `curl` alias (`Invoke-WebRequest`) prompts with a "Script Execution Risk" warning on plain `curl <url>` and will parse the body as HTML unless told not to — use `curl -UseBasicParsing <url>` to get a clean response without the prompt.
- PowerShell's console codepage (cp1252) can't print Hindi/Devanagari text — set `$env:PYTHONUTF8="1"` before running scripts that print non-ASCII text (and `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` if needed too).
- Inline `python -c "..."` with complex code (f-strings, braces, quotes) is unreliable in PowerShell — write a real `.py` file and run that instead.
- An `.xlsx` open in Excel will cause a Python `PermissionError` on save — ask the user to close it first.
- Windows Smart App Control can silently block unsigned native Python extension DLLs (this is what killed FAISS) — diagnose with `Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy" -Name VerifiedAndReputablePolicyState`.
- `sentence-transformers` 6.x renamed `get_sentence_embedding_dimension()` to `get_embedding_dimension()` — use the new name (already fixed in `embedding_service.py`).
- Running a script directly as `python scripts\some_script.py` does NOT put `backend/` on `sys.path`, so `from app.* import ...` fails with `ModuleNotFoundError: No module named 'app'`. Fix used in all scripts under `backend/scripts/`: insert `Path(__file__).resolve().parents[1]` (i.e. `backend/`) onto `sys.path` at the top of the script, before the `app.*` imports.
- Chroma's "cosine" `hnsw:space` returns `distance = 1 - cosine_similarity`, not the similarity itself — always convert (`similarity = 1 - dist`) before comparing to the configured threshold.
- Self-retrieval similarity is NOT exactly 1.0 even for a query identical to a stored document (e.g. 0.9699, not 1.0) — this is expected, not a bug: Chroma's HNSW index is an approximate-nearest-neighbor structure, not exact search.
- ChromaDB metadata values cannot be `None` (upsert fails) — for a field that's conceptually optional (e.g. FAQs' `expires_at`), omit the key entirely rather than setting it to `None`, and check with `metadata.get("key")` returning `None` for "not present" at read time.
- `collection.delete(where={...})` deletes directly by a metadata filter — no need to `get()` matching ids first unless you also want the count of what was deleted (as `clear()` does, via `get()` then `delete(ids=...)`).
- Killing a `uvicorn` process (even `Stop-Process -Force`) does not always free its port right away: `sentence-transformers`/`torch` can spawn a `multiprocessing` worker (`spawn_main(parent_pid=...)`) that inherits the listening socket handle and keeps it bound after the parent is gone, even though `Get-Process` no longer shows the original PID. If `Get-NetTCPConnection -LocalPort <port>` still shows the old (now-nonexistent) PID as owner after killing it, find and kill the orphaned `python.exe` child too (`Get-CimInstance Win32_Process -Filter "ProcessId=<id>"` on the stray PID shows the `spawn_main(parent_pid=...)` command line confirming it's the orphan) — the port frees immediately after.
- PowerShell wraps any native-command stderr (e.g. the harmless Hugging Face "unauthenticated requests to the HF Hub" warning on model load) as a `NativeCommandError` block when output is piped with `2>&1`. It is noise, not a failure — check the real exit/traceback, or filter those lines out with `Where-Object`.
- SQLite in WAL mode deletes its `-wal`/`-shm` side files when the last connection closes, so a missing `request_log.db-wal` right after a write is expected, not a bug.
- `TestClient(app)` without `with` does NOT run the app's startup event, so the embedding model loads lazily on the first request (~7 s). Any latency measurement through TestClient must discard a warm-up request first.
- Tooling (Claude sessions): the generic `create_file` tool writes into Claude's own sandbox, NOT onto the user's machine — files meant for the repo or for a one-off PowerShell helper must be written with Desktop Commander's `write_file` (absolute Windows path). For a throwaway helper outside the repo, `C:\Users\Public\` worked; delete it afterwards.
- Safe pattern for "temporarily mutate uncommitted app code to prove tests can fail": copy the file to `$env:TEMP`, mutate by exact-string `.Replace` (throw if the target text isn't found), run pytest, and restore in a `finally` block with a `Get-FileHash` before/after comparison — never `git checkout` while the file has uncommitted work.


## Day 3 progress (in progress; read this first next session)

**Process reminder:** one task at a time, wait for the user's confirmation after each (CLAUDE.md). Use Desktop Commander to act on the machine. Day 3 plan was proposed and CONFIRMED by the user; nothing from Day 3 is committed yet (user commits).

### Ground rules the user set for Day 3
- Never run tests/scripts against the real `data/chroma_db` in a way that mutates it; use the `isolated_faq_index` fixture (`tests/conftest.py`).
- No real Gemini calls without asking first (cost/quota).
- Any eval/benchmark rows written to the request log must use a non-`"chat"` origin (`summary()` filters to `'chat'` by default).
- Latency/accuracy numbers only from real runs; label anything indicative/small-sample; never invent README figures.
- Flag judgment calls (threshold, dataset changes, claims) instead of deciding silently. Do not relabel data to improve scores.

### Decisions already made (user-approved)
1. **Correctness definition for the benchmark:** a hit counts as correct only if the matched FAQ id equals `expected_faq_id`. A hit on a positive query that returns the WRONG FAQ is a wrong answer served (hurts precision AND counts as a miss for recall). Precision = correct hits / all hits; recall = correct hits / 60 positives; a negative query served as a hit is a false positive.
2. **Retrieval is threshold-independent:** embed + search each query ONCE, then apply all five thresholds (0.75/0.80/0.85/0.90/0.95) to the same candidate list. Lookup latency is therefore threshold-independent; do NOT fabricate per-threshold end-to-end latency.
3. **Evaluation searches the 30 frozen FAQs only** (`source="faq"` filter), never generated cache entries.
4. **Frontend stack change (approved, logged in PROJECT_PLAN.md decision log):** Vite 7 + `@vitejs/plugin-react` 5 + TypeScript 5.9 + npm override `"overrides": { "vite": { "rollup": "npm:@rollup/wasm-node@^4" } }`. Reason: Windows Smart App Control blocks the native `rolldown-binding...node` (Vite 8) and `rollup.win32-x64-msvc.node` (Vite 7). Verified in a throwaway scaffold: tsc + vite build + dev server + Tailwind v4 all work. Not yet verified: Axios/Router/Lucide/Recharts actually imported in a build.
5. **Frontend priority order:** Evaluation Lab and Chat Playground first, then Analytics Dashboard, then Cache Explorer. `frontend/` is still EMPTY (Day 2's frontend was never built). Chat Playground must cap input at 500 chars and handle a 422 from `/chat`.

### Day 3 plan status
| Step | What | Status |
|---|---|---|
| 1a | `source` filter on `vector_search.search()`, `cache_service.evaluate()`/`lookup()` (default None = unchanged) | DONE. `tests/test_source_filter.py` (7). |
| 1b | `vector_search.search_timed()` -> `TimedSearch(results, embed_ms, query_ms)`; `search()` delegates to it | DONE. `tests/test_search_timed.py` (5). embed_ms = 0.0 when no entries to search. |
| 1c | Pure function that applies threshold + negation guard to an already-retrieved candidate list; `evaluate()` calls it (single hit/miss rule, no behaviour change) + tests | DONE. `cache_service.decide_hit()` + `HitDecision`. `tests/test_decide_hit.py` (8). |
| 2 | `backend/evaluation/benchmark.py` engine + `POST /api/v1/evaluate` (body: `thresholds` default the five, `repetitions` default 3). Warm model first, discard one warm-up pass, `cache_store_generated` off, no Gemini, FAQ-only. Response: per-threshold TP/FP/FN/TN, precision, recall, hit rate, FP count, avg/P95 lookup latency with embed vs query separate, FP/FN example lists, run conditions (model, dataset size, repetitions, hardware info). Persist to NEW SQLite tables `eval_run` / `eval_result`; do NOT write eval rows to `request_log` (if the optional live-LLM benchmark ever writes rows, use origin `'benchmark'`). | DONE. `evaluation/benchmark.py` (`classify_threshold()` pure + `run_benchmark()`), `app/database/eval_log.py` (`save_benchmark_result()`), `app/schemas/evaluate.py`, `app/api/routes/evaluate.py`, wired in `main.py`. Tests: `test_benchmark_classify.py` (7), `test_benchmark_run.py` (6), `test_eval_log.py` (5), `test_evaluate_endpoint.py` (6). Design note: a persistence failure does NOT discard a computed result - `run_id` is `null` in the response instead (documented in the route's docstring), rather than the plan's literal text implying a hard failure. |
| 3 | Run it for real; HUMAN GATE: show the five-threshold table, then FP/FN examples one at a time with a suspected cause (threshold / labels / retrieval / safety logic); user chooses the final threshold | **DONE.** Threshold **locked at 0.87** (`eval_run id=2`: precision 0.712, recall 0.700, hit rate 59.0% - see "Step 3" below and `PROJECT_PLAN.md`'s decision log). Borderline labels Q-079/Q-080/Q-081/Q-085 resolved as **no relabel**. `last_run_examples.json` and `last_run_examples_087.json` kept tracked in Git (user's call, also in the decision log) - not gitignored. |
| 4 | Fixes for critical false positives, ONLY what the user approved in Step 3 (parked: FAQ-018 wrong-topic hit, FAQ-026 near-miss, Q-076/077/082/084 no-matching-FAQ false positives, Hindi/Hinglish retrieval weakness, `NEAR_MISS_MARGIN` overlap) | **DONE** - all four items (a-d) resolved; see "Step 4 progress" below. Only code change: the (b) margin gate. |
| 5 | Direct-LLM vs cache-assisted comparison. NEEDS USER APPROVAL BEFORE ANY GEMINI CALL (sample size, e.g. 20; sequential vs concurrent). Label results small-sample/indicative; token savings = estimate from measured calls | pending |
| 6 | TTL/invalidation + negation test audit; fill gaps only | pending |
| 7 | Frontend: smoke-tested stack above; scaffold in `frontend/`, then pages in the priority order | pending |
| 8 | README (does not exist yet), architecture diagram, limitations, interview notes; user approves every claim; user records screenshots/demo | pending |

Test suite now: **185 passed** (153 + 8 + 13 + 5 + 6), 2 pre-existing `on_event` deprecation warnings.

### Step 3: real benchmark run results (threshold decision MADE — 0.87 locked in)

Ran `backend/scripts/run_day3_benchmark.py` for real: the actual embedding model, the REAL `data/chroma_db` (never `isolated_faq_index` - this is the genuine production index, read-only), the real 100-query `evaluation_queries.json`, 3 repetitions, all five thresholds. Verified non-mutating via a before/after logical-content hash of the whole collection (not raw file bytes - those are expected to change on mere read, see the gotcha below) - identical, 30 entries. Persisted as **`eval_run id=1`** in the real `backend/data/request_log.db` (`eval_run`/`eval_result` tables). Full per-threshold FP/FN example lists (every one, not just highlights) written to `backend/evaluation/last_run_examples.json` (not yet gitignored - ask the user whether to add it, it's a regenerable run artifact).

**Real latency** (300 samples, threshold-independent): embed avg 32.0 ms / P95 37.2 ms; query avg 4.9 ms / P95 5.5 ms; total avg 36.9 ms / P95 42.4 ms. Machine: Windows-11, AMD64 16-core.

**Real five-threshold table:**

| threshold | TP | FP | FN | TN | wrong-FAQ | precision | recall | hit rate |
|---|---|---|---|---|---|---|---|---|
| 0.75 | 48 | 38 | 12 | 2 | 11 | 0.495 | 0.800 | 97.0% |
| 0.80 | 48 | 38 | 12 | 2 | 11 | 0.495 | 0.800 | 97.0% |
| 0.85 | 44 | 20 | 16 | 20 | 9 | 0.603 | 0.733 | 73.0% |
| 0.90 | 26 | 1 | 34 | 39 | 2 | 0.897 | 0.433 | 29.0% |
| 0.95 | 1 | 0 | 59 | 40 | 0 | 1.000 | 0.017 | 1.0% |

**Headline finding presented to the user:** none of the five tested thresholds is clearly good. 0.75/0.80 serve almost everyone (97% hit rate) but are wrong more often than right (precision 0.495). 0.90 is finally precise (0.897) but silently drops 57% of genuine questions to the LLM (recall 0.433). Steep cliff between 0.85→0.90 (recall 0.733→0.433) - a lot of genuine paraphrase pairs just don't score that high with e5-small. **The current provisional 0.87 sits between the 0.85 and 0.90 rows and was NOT one of the five tested values initially** - a dedicated run (`eval_run id=2`, `thresholds=[0.87]`, same real index/dataset/conditions) was then made, giving **precision 0.712, recall 0.700, hit rate 59.0%**, written to `backend/evaluation/last_run_examples_087.json`. **Decision: the user locked in 0.87** - it beats 0.85 on both precision and recall simultaneously and is a cleaner balance than either neighbouring tested value. Full reasoning in `PROJECT_PLAN.md`'s decision log.

**FP/FN causes walked through with the user, at threshold=0.85 (closest tested value below 0.87), each tagged with a suspected cause:**
- **False positives (20):** (a) dataset-designed hard negatives scoring high anyway (Q-062, Q-067, Q-069/070/071/072/073/075 - Hindi/Hinglish) - inherent embedding-similarity limit, matches the ~30% FP rate the Day 1 decision log predicted; (b) "no matching FAQ at all, served anyway" (Q-076, Q-077, Q-078 [the known FAQ-026 near-miss], Q-082, Q-084) - same root cause as already-flagged findings #3/#4, now confirmed as a *pattern* (5 instances), not a one-off; (c) **borderline dataset-label candidates, resolved by the user as NO RELABEL**: Q-079 ("track someone else's order"), Q-080/Q-081 (COD safety/tip questions), Q-085 (Hindi reorder-after-cancel) - these stay as designed hard negatives.
- **False negatives (16):** 7 of 16 are pure threshold misses (correct FAQ found, just under 0.85: Q-003, Q-014, Q-018, Q-028, Q-042, Q-050, Q-052); 9 of 16 are wrong-FAQ-retrieved (Q-004, Q-005, Q-013, Q-017, Q-021, Q-022, Q-024, Q-029, Q-060), 5 of those Hindi/Hinglish - confirms finding #1's retrieval-weakness pattern again, not threshold-fixable.
- **Reassuring negative result:** Q-061 ("I cannot cancel my order") does NOT appear in any FP list at ANY threshold - the negation guard holds up on the full real run.

**All three open items from Step 3 are now resolved (see `PROJECT_PLAN.md`'s decision log for full reasoning):**
1. **Threshold: locked at 0.87** (`eval_run id=2` numbers above).
2. **Q-079/Q-080/Q-081/Q-085: no relabel** - stay as designed hard negatives.
3. **Gitignore: both `last_run_examples.json` and `last_run_examples_087.json` stay tracked in Git**, by the user's choice.

Step 4 is now unblocked. Note the FP/FN breakdown above is from the 0.85 row (closest tested value below 0.87, run before 0.87 itself was benchmarked) - Step 4's fixes should be validated against the **locked 0.87** config (e.g. rerun `run_day3_benchmark.py` with `thresholds=[0.87]` after each fix), not re-derived from the 0.85 numbers above.

### Step 4 progress (in progress; real FP/FN list re-pulled at the locked 0.87, see `last_run_examples_087.json`)

At 0.87 there are 11 real false positives: 6 are the already-resolved hard negatives (Q-062, Q-070, Q-079, Q-080, Q-081, Q-085 - no relabel, accepted per Step 3) and 5 are the "no matching FAQ exists" pattern below. FAQ-018's Task 11 false positive isn't itself a scored FP in this 100-query set, but FAQ-018 shows up as a wrong-FAQ magnet in one false negative (Q-029), suggesting the same underlying issue. 10 of 16 false negatives are Hindi/Hinglish, strongly confirming finding #1.

| Item | Status |
|---|---|
| (a) "No matching FAQ exists" false positives: Q-076, Q-077, Q-082, Q-084, and Q-078 (the FAQ-026 case - now a wrong HIT at 0.878, not a miss, so Day 2's near-miss-context fallback no longer reaches it) | **RESOLVED - documented as a known limitation, no code change** (user's choice over a narrow pattern-specific guard or a cross-encoder reranker - see `PROJECT_PLAN.md` decision log for the full option comparison). Each query asks about a scenario the 30-FAQ corpus genuinely doesn't cover; the match is word-overlap-driven (e.g. "cancel"+"refund"/"order"), not real topical similarity - the same "embedding similarity can't distinguish close-wording/different-intent pairs" limit already logged for the hard negatives, not something a threshold or a small guard can close without a real architectural change. Will be written up in the README's limitations section (Step 8). |
| (b) FAQ-018 wrong-topic retrieval quality | **RESOLVED - margin gate implemented** (user chose it over documenting-only / rewriting FAQ-018's text). Root cause: not FAQ-018 specifically (mild hub only) but e5-small's compressed score range, where right-vs-wrong FAQs often differ by ~0.01. Fix: `settings.min_top_margin = 0.010`, `cache_service.decide_hit(..., min_margin)`, FAQ-vs-FAQ only, negation checked first; `margin_blocked` flag on `HitDecision`/`ThresholdDecision`. Real result at 0.87: precision 0.712 -> 0.776, recall 0.700 -> 0.633, hit rate 59% -> 49%, wrong-FAQ hits 6 -> 3 (in-sample, see `PROJECT_PLAN.md` decision log for caveats, incl. out-of-sample "Can I return my order?" now a miss). Tests: `tests/test_margin_gate.py` (9) + two deliberate-miss regression tests in `test_cache_service_core.py` (Q-041, plan example). NOT done: `margin_blocked` in request log / `/chat` response; margin in benchmark run conditions. Uncommitted. |
| (c) Hindi/Hinglish retrieval weakness | **RESOLVED - documented as a known limitation, no code change** (user chose it over a Devanagari-only lower threshold, extra Hindi/Hinglish passages, or a larger model). Two distinct effects: Hindi = score offset (~0.881 vs ~0.903 avg similarity to the correct FAQ; right FAQ ranked first 13/15, 4 of 6 misses are just under 0.87); Hinglish = real retrieval weakness (right FAQ first only 10/15, English loanwords dominate, FAQ-022 COD is a magnet for Q-004/Q-052/Q-060). Gap is modest, not the "10 of 16" the earlier note implied. Full numbers + options in `PROJECT_PLAN.md` decision log; larger multilingual model is the future-work item for the README's limitations section (Step 8). |
| (d) `NEAR_MISS_MARGIN` overlap | **RESOLVED - documented as a known limitation, no code change; `NEAR_MISS_MARGIN` stays 0.05** (user chose it over tightening to 0.03/0.02 or removing near-miss context). Measured at 0.87 + margin gate: 32 of 51 eval misses get near-miss context, only 10 (31%) relevant; shrinking the margin doesn't improve selectivity (22-35% at every setting) and neither similarity nor top-1/top-2 lead separates relevant from irrelevant. Answer quality unaffected; real costs are the noisy `used_near_miss_context`/`near_miss_id` flag and that `cache_eligibility.py` won't cache near-miss-context answers (63% of eval misses excluded from write-back; eval set is negative-heavy). Also: misses blocked at >= 0.87 by the (b) margin gate/negation guard get no context (5 of 12 had the relevant FAQ on top) - not changed. Whether near-miss context improves answers at all is unmeasured (could be checked in Step 5, needs user approval before any Gemini call). Full numbers in `PROJECT_PLAN.md` decision log; README limitations (Step 8): the flag means "context offered", not "useful". |

**Step 4 is COMPLETE (a-d all resolved).** Net code change from Step 4: only the (b) margin gate. Suite: 194 passed. All Step 4 work is uncommitted (user commits). Next: Step 5 (direct-LLM vs cache-assisted comparison) - NEEDS USER APPROVAL BEFORE ANY GEMINI CALL (sample size, sequential vs concurrent); propose the plan and wait for confirmation first.

### Uncommitted Day 3 changes (as of the end of Step 3's run)
`PROJECT_PLAN.md` (decision-log entry), `backend/app/services/vector_search.py`, `backend/app/services/cache_service.py` (now also `decide_hit()`/`HitDecision`), `backend/app/database/connection.py` (schema v2: `eval_run`/`eval_result`), `backend/app/main.py` (evaluate router wired in), and this `HANDOFF.md` section - all modified-but-uncommitted. New, untracked: `backend/app/database/eval_log.py`, `backend/app/schemas/evaluate.py`, `backend/app/api/routes/evaluate.py`, `backend/evaluation/benchmark.py`, `backend/scripts/run_day3_benchmark.py`, `backend/evaluation/last_run_examples.json` (run artifact, see open item 3 above), and the test files `test_source_filter.py`, `test_search_timed.py`, `test_decide_hit.py`, `test_benchmark_classify.py`, `test_benchmark_run.py`, `test_eval_log.py`, `test_evaluate_endpoint.py`. **Also:** the real `backend/data/request_log.db` now has a genuine `eval_run id=1` row from this session's real run (not a test artifact - this is real, intentional data, do not treat it as something to clean up).

### Findings and gotchas from this session
- **Real `chroma_db` files change when merely read.** Running `tests/test_cache_service_core.py` (read-only, no insert/delete/clear calls) alters `data_level0.bin`, `length.bin` and `chroma.sqlite3` with identical sizes; the logical contents (30 entries, all `source: faq`, ids/documents/metadata/embeddings) were identical before and after (verified on copies, same logical hash `7ff51ba0...af889c`). It is Chroma re-persisting its HNSW index on open, not data mutation. So a raw file hash is NOT a valid "unmutated" check for the real index; use a logical-content hash (dump ids/documents/metadatas/embeddings from a COPY of `chroma_db` via a small script) before and after. Tests using `isolated_faq_index` leave the real index byte-identical.
- `NODE_ENV=production` is set in the Desktop Commander shell, so `npm install` silently skips devDependencies (typescript, vite plugins). Use `npm install --include=dev`.
- Vite's dev server on this machine listens on IPv6 `::1` only: open `http://localhost:5173`, not `127.0.0.1`.
- PowerShell pitfalls hit: `diff` is an alias for `Compare-Object` and shadows a function named `Diff` (name helpers `Show-...`); `Set-Content -Encoding UTF8` in Windows PowerShell 5.1 writes a BOM that breaks `package.json` parsing in Vite's PostCSS search (write with `[IO.File]::WriteAllText(..., (New-Object Text.UTF8Encoding($false)))`); a one-line cmd command with `set ... && (if exist ...)` and parentheses in `echo` fails; `$LASTEXITCODE` after piping into `Select-Object` is unreliable (read the actual output); a `Start-Process` dev server must be killed afterwards (kill by command line matching the temp path/port) or it keeps the port.
- The generic `create_file` tool writes to Claude's sandbox, not the user's machine; use Desktop Commander `write_file` with absolute Windows paths for repo files.
- Eval dataset shape: 100 queries; positives 30 en / 15 hi / 15 hinglish; negatives 28 en / 8 hi / 4 hinglish; 20 of the 40 negatives carry an `expected_faq_id`. Fields: `query_id, query_text, expected_faq_id, expected_match, category, language`.
- Smoke-test temp folders were deleted; repo had no stray files from them.
