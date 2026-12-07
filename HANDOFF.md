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
| 7 | SQLite request/performance logging | Not started — `app/database/` exists as an empty stub, not yet implemented |
| 8 | API tests | Not started |

**Next step for next session:** Day 2 Backend Task 7 — SQLite request/performance logging (`app/database/` is an empty stub). Wait for user confirmation before starting it, per `CLAUDE.md`.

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
