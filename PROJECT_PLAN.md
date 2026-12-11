# Multilingual Semantic Cache for an AI FAQ Chatbot

## Decision log

- **Day 1 — Vector store changed from FAISS to ChromaDB.** The plan originally specified
  `faiss-cpu` with `IndexFlatIP`. On the development machine, Windows Smart App Control blocked
  FAISS's native `_swigfaiss` binary (an unsigned compiled extension with no reputation history),
  and turning off Smart App Control is a one-way change the developer chose not to make. ChromaDB
  was tested (import + a real add/query round trip) and confirmed working on the same machine.
  ChromaDB also provides native ID-based delete/update and metadata filtering, which removes the
  soft-delete workaround FAISS's `IndexFlatIP` would have needed for TTL/invalidation. Trade-off:
  ChromaDB pulls in a heavier dependency tree (onnxruntime, grpcio, a Kubernetes client,
  OpenTelemetry exporters) that this project does not otherwise need. All other stack choices are
  unchanged.

- **Day 1 — Embedding model changed from MiniLM to e5-small.** The plan originally specified
  `paraphrase-multilingual-MiniLM-L12-v2`. A diagnostic against the real 30-FAQ / 100-query
  dataset found this model's cosine-similarity scores for positive (should-match) and negative
  (should-not-match) pairs overlapped across almost the entire 0-1 range: no threshold in the
  plan's suggested 0.75-0.95 band gave usable recall (missing 67-98% of true positives depending
  on the threshold tried). A larger general-purpose alternative, `paraphrase-multilingual-mpnet-base-v2`,
  was tested and did not meaningfully help - both distributions simply shifted upward together.
  `intfloat/multilingual-e5-small` was tested next because it is trained specifically for
  retrieval (not general semantic-textual-similarity), and gave a genuinely usable
  precision/recall curve: positive scores cluster 0.82-0.95, negative scores cluster 0.74-0.90.
  Provisional threshold candidates from this quick sweep: ~0.84 (98% recall, 63% false-positive
  rate), ~0.87 (82% recall, 30% false-positive rate), ~0.90 (47% recall, 2.5% false-positive
  rate). These are not final - Day 3's formal benchmark across five thresholds, with real
  latency numbers, will make the final call. Trade-off: this model requires prefixing all text
  with `"query: "` or `"passage: "` depending on which side of a search is being encoded, which
  the plan's original model did not need - this is implemented as two separate methods
  (`encode_queries` / `encode_passages`) on the embedding service rather than one generic
  `encode()`, specifically so this distinction cannot be silently gotten wrong at a call site.

- **Day 1 — Planned (not yet built): near-miss context-assisted fallback for Day 2's LLM
  service.** While testing Task 9's threshold logic, a real eval query ("Who delivers faster,
  you or other apps?") scored just above threshold against FAQ-026 ("How fast is delivery?")
  but was correctly labelled a negative - the FAQ answer can't address a comparison against
  competitors, so it must not be served as a direct cache hit. The eval label stays negative;
  no dataset change needed. However, on a cache miss, `cache_service.ThresholdDecision` already
  retains the full ranked candidate list (not just the pass/fail outcome), including near-miss
  candidates and their answers. The plan going forward: Day 2's Gemini service can check for a
  near-miss candidate on a miss and pass its answer in as context, enabling a hedged reply like
  "I don't have that specific comparison, but we usually deliver in X minutes" instead of either
  a flat cache hit or a context-free LLM call. This is a prompt-construction detail for the LLM
  service, not a new dependency or infrastructure change - deferred to Day 2 by design, not
  forgotten.

- **Day 3 — Frontend bundler: Vite 7 with rollup replaced by its WASM build.** The frontend
  stack is unchanged (React, TypeScript, Vite, Tailwind, Axios, Recharts, React Router, Lucide),
  but two tooling versions are pinned for the same reason FAISS was replaced on Day 1: Windows
  Smart App Control blocks unsigned native binaries. A throwaway scaffold (outside the repo)
  showed Vite 8's bundler binding (`rolldown-binding.win32-x64-msvc.node`) and Vite 7's
  `rollup.win32-x64-msvc.node` are both refused. Vite 7 with an npm override
  (`"overrides": { "vite": { "rollup": "npm:@rollup/wasm-node@^4" } }`) built successfully
  (`tsc` + `vite build`, Tailwind v4 utilities compiled) and served a dev server, so the frontend
  uses Vite 7, `@vitejs/plugin-react` 5, TypeScript 5.9 and that override. Trade-off: the WASM
  rollup is somewhat slower than native (not noticeable at this project's size) and the override
  must be kept in `package.json`. Environment notes: `NODE_ENV=production` is set on the dev
  machine, which makes npm skip devDependencies, so install with `npm install --include=dev`;
  Vite's dev server listened on IPv6 only, so open `http://localhost:5173`, not `127.0.0.1`.
  Axios, React Router, Lucide and Recharts were installed in the test but not yet imported by
  any build, so they are expected (not verified) to be unaffected.

- **Day 3 — Final similarity threshold locked at 0.87 (user decision).** Step 3's formal
  five-threshold benchmark (`eval_run id=1`, real `data/chroma_db`, 100-query set, 3
  repetitions) showed none of the five plan thresholds (0.75/0.80/0.85/0.90/0.95) was a clean
  choice: 0.75/0.80 tied at precision 0.495 / recall 0.800 / hit rate 97.0%; 0.85 gave precision
  0.603 / recall 0.733 / hit rate 73.0%; 0.90 gave precision 0.897 / recall 0.433 / hit rate
  29.0%; 0.95 gave precision 1.000 / recall 0.017 / hit rate 1.0%. The user asked for 0.87's
  exact numbers before deciding; a dedicated run (`eval_run id=2`, same real index/dataset/
  conditions, `thresholds=[0.87]`) gave **precision 0.712, recall 0.700, hit rate 59.0%** -
  better than 0.85 on both precision and recall simultaneously, and closer to a usable
  precision/recall balance than either neighbouring tested value. The user locked in **0.87**
  on this basis (`backend/app/core/config.py`'s `similarity_threshold`, no longer provisional).
  This does not fix the retrieval-quality and dataset-shape issues already flagged (FAQ-018
  wrong-topic hit, FAQ-026 near-miss, the Q-076/077/082/084 no-matching-FAQ pattern, Hindi/
  Hinglish retrieval weakness, `NEAR_MISS_MARGIN` overlap) - those are Day 3 Step 4, explicitly
  deferred to a separate fix pass rather than chased via threshold choice alone. The four
  borderline dataset-label candidates raised during Step 3's FP review at the 0.85 row
  (Q-079, Q-080, Q-081, Q-085) were reviewed and resolved as **no relabel** - they stay as
  designed hard negatives, not treated as mislabelled data.

- **Day 3 — Run-artifact JSON files kept tracked in Git (user decision).** `eval_run` outputs
  `backend/evaluation/last_run_examples.json` (id=1, the five-threshold sweep) and
  `backend/evaluation/last_run_examples_087.json` (id=2, the 0.87-only confirmation run) are
  both regenerable by rerunning `backend/scripts/run_day3_benchmark.py`, which made them
  gitignore candidates. The user chose to keep both tracked in Git instead, as a record of the
  exact evidence the threshold decision above was based on - neither file is added to
  `.gitignore`.

- **Day 3 — "No matching FAQ exists" false positives left as a documented limitation, not a code
  fix (user decision).** At the locked 0.87 threshold, five eval queries ask about a scenario the
  30-FAQ corpus genuinely does not cover - withdrawing an already-submitted refund/return request
  (Q-076, Q-077), a delivery-speed competitor comparison (Q-078, the known FAQ-026 near-miss,
  which now scores 0.878 - *above* 0.87, so it is a wrong hit rather than a miss, and Day 2's
  near-miss-context fallback no longer reaches it), changing the delivery address after placing
  an order (Q-082), and exchanging an item for a different size instead of returning it (Q-084).
  Each lands on a topically-adjacent FAQ (FAQ-020, FAQ-026, FAQ-006, FAQ-012) via word overlap -
  "cancel"/"refund"/"order", "delivery", etc. - not real topical match. Three options were
  considered: (1) document as a known limitation, no code change; (2) a narrow keyword/action-
  mismatch guard scoped to these five patterns, same shape as `negation_guard.py`; (3) a cross-
  encoder reranker as a general second-stage check on top-1, which would need a new model
  dependency and add latency. The user chose (1): a five-pattern-specific heuristic would be
  overfit to this exact eval set rather than a real fix, and this is the same "embedding
  similarity genuinely can't distinguish close-wording/different-intent pairs" limit already
  logged for the hard-negative false positives above - not something threshold tuning or a small
  guard can close without a real architectural change (option 3), which is out of scope for this
  pass. No code was changed for this item; it is tracked here and in the eventual README's
  limitations section (Day 3 Step 8).

- **Day 3 — FAQ-018 wrong-topic retrieval: root cause + fix = a top-1 vs top-2 margin gate
  (user decision, "go with your recommendation").** Investigation against the real index and
  the 100 eval queries found FAQ-018 is NOT a uniquely bad "magnet": its mean similarity to the
  eval queries is 0.830 vs 0.816 for the corpus, and it is top-1 for 6 queries (max is 7,
  FAQ-022). The real cause is e5-small's compressed score range - almost every FAQ scores
  0.80-0.90 against any order-related query, so the right-vs-wrong lead is often ~0.01 (Q-029:
  wrong FAQ-018 0.8922, FAQ-017 0.8870, correct FAQ-015 0.8836) - plus FAQ-018's long,
  first-person indexed text ("I'm missing an item from my order - ...") which pulls in vague
  "my order ... refund/return" queries (Task 11's "I cannot return my order." -> FAQ-018 at
  0.8723). Options considered: (1) document as a known limitation; (2) rewrite FAQ-018's
  indexed text - tested three rewrites in memory, none changed any benchmark number and none
  fixed Q-029, so rejected as whack-a-mole; (3) a minimum top-1 vs top-2 margin gate. The user
  chose (3): `settings.min_top_margin = 0.010`, applied in `cache_service.decide_hit()` after the
  threshold and negation guard; a hit whose lead over the best competing *FAQ* is strictly below
  0.010 is a miss (-> Gemini). Only FAQ-source candidates take part (generated cache entries are
  near-duplicates of FAQs by construction, so they neither compete nor get gated). Real result
  at threshold 0.87, 100 queries, in-memory benchmark path (margin 0 reproduces `eval_run id=2`
  exactly): TP/FP/FN/TN 42/11/18/29 -> 38/8/22/32; precision 0.712 -> 0.776; recall 0.700 ->
  0.633; hit rate 59% -> 49%; wrong-FAQ hits 6 -> 3. Removed false positives: Q-070, Q-077,
  Q-084; removed wrong-FAQ hits: Q-013, Q-017, Q-029; correct hits traded away: Q-019, Q-025,
  Q-041, Q-051. **Caveats:** 0.010 was chosen in-sample on the same 100 queries (4 correct hits
  lost vs 7 bad hits removed - small and noisy), and it does NOT fix the "I cannot return my
  order." probe (lead 0.0103). Out-of-sample cost found while running the suite: the plan's own
  "Can I return my order?" (FAQ-012 0.8921 vs FAQ-006 0.8902, lead 0.0019) is now a miss; both
  that and Q-041 have regression tests asserting the new deliberate-miss behaviour. Set
  `MIN_TOP_MARGIN=0` to disable. `margin_blocked` is exposed on `ThresholdDecision`/`HitDecision`
  but not yet in the request log or `/chat` response, and the benchmark's run conditions do not
  record the margin (schema change, deferred).

- **Day 3 — Hindi/Hinglish retrieval weakness left as a documented limitation, not a code fix
  (user decision, option 1).** Measured on the 60 positive eval queries at the locked 0.87 +
  margin 0.010 (in-memory, real model, English-only FAQ corpus): the "Hindi/Hinglish weakness"
  is two distinct effects, not one. **Hindi (Devanagari)** is a score-offset problem: the right
  FAQ is ranked first 13/15 times (English: 25/30), but its average similarity is ~0.881 vs
  ~0.903 for English, so 4 of its 6 misses (Q-018, Q-030, Q-042, Q-050) are correct-top-1 hits
  that fall just under the threshold; the other two are wrong-FAQ retrievals (Q-014 ranks the
  right FAQ 15th, Q-022). **Hinglish** is a genuine retrieval problem: right FAQ ranked first only
  10/15 times, and all 5 of its wrong-top-1 misses put it at rank 2-7 (Q-004, Q-024, Q-028, Q-052,
  Q-060) - romanized Hindi function words carry almost no signal for e5-small, so English
  loanwords ("order", "delivery") dominate, and FAQ-022 (Cash on Delivery) is top-1 for Q-004,
  Q-052 and Q-060. Hindi + Hinglish are exactly half the positives and about half the false
  negatives, so the real gap is modest (recall roughly 63% vs 77% for English, before the margin
  gate), and the earlier "10 of 16 false negatives are Hindi/Hinglish" overstated it. Options
  considered: (1) document as a known limitation; (2) a Devanagari-only lower threshold (~0.84):
  Hindi true positives 9 -> 12/15 but false positives 1 -> 4/8, a 3-for-3 trade on a 15/8-query
  sample, and lowering it for Hinglish added false positives with no true positives; (3) index
  Hindi/Hinglish paraphrases of each FAQ as extra passages: Hinglish top-1 retrieval 10 -> 15/15
  but served correct hits unchanged at 10/15, English top-1 down 1-2 queries, and the paraphrases
  were written by the assistant (not independent) and change the corpus; (4) a larger
  multilingual model (e.g. multilingual-e5-base): not measured, ~1.1 GB download, and would
  invalidate the locked 0.87 / 0.010 calibration. The user chose (1): nothing tested improved the
  served-correct-hit count in a way that was not noise or a trade-off, and this fits the MVP
  scope. No code changed. To be written up in the README's limitations section (Day 3 Step 8),
  with option (4) as the natural future-work item.

- **Day 3 — `NEAR_MISS_MARGIN` overlap left as a documented limitation, not a code fix (user
  decision, option 1).** Measured against the real index at the locked setup (0.87 threshold,
  margin gate 0.010, FAQ-only, 100 eval queries, 51 misses; "relevant" = the top candidate is the
  FAQ the query is genuinely about). With the current `NEAR_MISS_MARGIN = 0.05` (band
  [0.82, 0.87)), 32 of 51 misses receive near-miss context but only 10 (31%) of those contexts
  are relevant; shrinking the margin does not improve selectivity (0.03: 8 of 23 = 35%; 0.02: 4
  of 14 = 29%; 0.01: 2 of 9 = 22%) - it only removes relevant and irrelevant contexts alike.
  Neither similarity (mean 0.850 relevant vs 0.848 irrelevant) nor top-1/top-2 lead (0.0115 vs
  0.0089) separates the two groups, so no cheap numeric selector exists - the same
  embedding-resolution limit as the hard negatives. Answer quality is not affected (Gemini is
  instructed to use the context only if relevant, and correctly ignored it in the airspeed
  example); the measured costs are (1) `used_near_miss_context` / `near_miss_id` in the API
  response and request log are noisy signals (~two-thirds of in-band contexts irrelevant), and
  (2) `cache_eligibility.py` refuses to cache any answer generated with near-miss context, so 32
  of 51 eval misses (63%) are excluded from write-back (the eval set is negative-heavy; real
  traffic would likely see a smaller share). Separately, the (b) margin gate means misses blocked
  at >= 0.87 (12 of 51, 5 with the relevant FAQ on top: Q-019, Q-025, Q-041, Q-051, Q-061) get no
  near-miss context because `llm_service._pick_near_miss()` only offers context below the
  threshold; extending it was not proposed (new behaviour). Options considered: (1) document as
  a known limitation; (2) tighten to 0.03 or 0.02 (0.03: -7 irrelevant / -2 relevant contexts,
  write-back exclusions 32 -> 23; 0.02: -12 / -6, exclusions -> 14); (3) remove near-miss context
  entirely. The user chose (1): the trade in (2) is small and in-sample, there is no measurement
  yet of whether near-miss context improves answers at all (Step 5's Gemini comparison, which
  needs user approval before any call, is where that could be measured), and (3) would drop the
  one documented working case (Q-003). No code changed; `NEAR_MISS_MARGIN` stays 0.05. To be
  written up in the README's limitations section (Day 3 Step 8): the flag is "context offered",
  not "context was useful".

- **Day 3 — Step 5: direct-LLM vs. cache-assisted comparison, real Gemini calls (user-approved
  plan: n=20 fixed/stratified sample, sequential calls, near-miss sub-test included).** A named,
  reproducible 20-query subset of the 100-query eval set (`backend/scripts/run_day3_step5_comparison.py`,
  `SAMPLE_QUERY_IDS`) was run two ways: "direct LLM" (Gemini called with no cache lookup at all)
  and "cache-assisted" (the real `cache_service.lookup(source="faq")` pipeline, Gemini called only
  on a miss). No write-back occurred (`cache_service.insert()` never called), so the real
  `data/chroma_db` was not touched. All rows logged to `request_log` with `origin="benchmark"`,
  not `"chat"`, so the `/chat`-only analytics dashboard is unaffected. **Result (10 hits / 10
  misses out of 20): hit-labeled queries averaged 52 ms cache-assisted vs. 2,404 ms direct
  (~46x faster, 0 vs. 10 LLM calls); miss-labeled queries averaged 2,597 ms cache-assisted vs.
  2,891 ms direct (comparable, since both make one real Gemini call either way - the lookup
  itself only adds ~30-45 ms).** Measured (not estimated) token usage on the 10 direct calls
  corresponding to avoided hits: 1,772 tokens total (~177/query) - the real, sample-specific
  token saving, not a general per-query estimate. **Near-miss sub-test (4 pairs, with vs. without
  near-miss context, capped per the approved plan):** Q-003 (the documented genuine near-miss)
  showed context clearly helping - the with-context answer named the app's actual 4-stage order
  status flow, the without-context answer was generic; Q-024 showed a plausible but smaller
  improvement (context added a real policy nuance about opened/used items); Q-068 and Q-100
  (irrelevant near-miss context, per Step 4(d)'s finding that most in-band contexts are
  irrelevant) showed Gemini correctly ignoring the irrelevant context in both the with- and
  without-context answers - no case produced a worse or hallucinated answer. n=4 is far too small
  to resolve Step 4(d)'s open question generally, but is a reassuring data point that the system
  instruction's "use only if genuinely relevant" guard is doing its job at this sample size.
  **Operational finding, not a dataset/threshold decision:** the Gemini free tier's 15
  requests/minute cap was hit mid-run on unthrottled sequential calls (6 direct + 4 miss + 2
  sub-test calls failed with `429 RESOURCE_EXHAUSTED`); fixed by a second, targeted run
  (`backend/scripts/run_day3_step5_retry.py`) retrying exactly those 12 calls with a 5-second
  pace between every Gemini call - all 12 then succeeded, and every number reported above is from
  the error-free, retried data (the raw 429 responses were never counted as misses or folded into
  latency figures). Flagged as a real constraint worth a line in the README: an unthrottled
  direct-LLM-only system under modest concurrent load would need its own backoff/queueing, which
  a cache avoids simply by not making half the calls. Full per-query answers (including both
  near-miss sub-test answers) in `backend/evaluation/step5_comparison_results.json`. Caveats
  (stated plainly, not to be dropped when this is summarized elsewhere): n=20 is a small,
  deliberately stratified sample, not a random one - no precision/recall-style percentage should
  be generalized from it; "direct LLM" means skipping the cache lookup for that call, not a
  hypothetical system that never had a cache.

- **Day 3 Step 6 — TTL/invalidation + negation guard audit; all four found gaps fixed.**
  Audited the existing TTL/expiry logic (`cache_service.py`) and negation guard
  (`negation_guard.py`) against the project's stated requirements and existing test coverage,
  with no code changes until gaps were confirmed by reproduction against a temporary (non-
  production) Chroma index and proposed for approval. Baseline: 194 tests passing. Found and
  user-approved 4 gaps; **all four implemented:**
  1. *(fixed)* **Negation-guard spelling coverage.** The curly apostrophe (`'`, U+2019 - common
     from phone/chat autocorrect), the no-apostrophe spellings `cant`/`dont`, and the Hinglish
     short form `nhi` were not recognized as negation markers, so e.g. "I can't cancel my order"
     with a curly apostrophe, or "order cancel nhi ho raha hai", were NOT blocked when they
     should have been. Fixed in `negation_guard.py`: curly apostrophe is normalized to straight
     ASCII apostrophe before the existing `n't`-contraction regex runs (so it still becomes
     " not" and tokenizes as its own token), and `cant`/`dont`/`nhi` were added directly to
     `_NEGATION_MARKERS` as whole-token markers.
  2. *(fixed)* **Negation guard broke once generated answers get written back.** The guard
     assumed every stored FAQ/cache document is phrased affirmatively - true for the original 30
     FAQs, but no longer true once `cache_service.insert()` writes back a generated answer whose
     *question* text is itself a negated query (e.g. a user asks "I cannot cancel my order.",
     gets a real Gemini answer, and that exact negated question is now the stored document).
     Asking the identical negated question again was being blocked every time - a correctness
     bug (never serves its own cache entry) and a real cost bug (a new Gemini call, and another
     near-duplicate cache write, on every repeat). Fixed in `negation_guard.py`:
     `is_negation_mismatch()` now checks negation on BOTH sides - an intent only counts as
     "affirmed" by the matched document if it is present there AND NOT itself negated. A query
     that negates an intent the document also negates (same phrasing pattern) is now correctly
     treated as a hit, not a mismatch. The original documented behaviour (negated query against
     an affirmative FAQ, e.g. FAQ-006) is unchanged and still covered by its original test.
  - Added 9 new unit tests to `tests/test_negation_guard.py` (spelling coverage: straight
    apostrophe regression, curly apostrophe, no-apostrophe `cant`/`dont`, Hinglish `nhi`;
    negated-document handling: negated-query-vs-negated-document hit, differently-phrased
    negated-document hit, negated-query-vs-affirmative-document still blocked (regression),
    and the documented out-of-scope reverse case). Full suite: 203 passed (194 baseline + 9 new),
    no regressions.
  3. *(fixed)* **Retired FAQs survived a rebuild.** `faq_index_service.build()` only upserted,
     so an FAQ removed from `faqs.json` stayed in the index (rebuilt with 29 FAQs, index still
     held 30) and its old answer could still be served. `build()` now deletes `source=="faq"`
     records whose ID is no longer in the file; runtime cache entries are never touched.
  4. *(fixed)* **Expired entries took search slots.** Expiry was only filtered in Python after
     retrieval, so many expired duplicates could push the runner-up FAQ out of the fetched
     candidates; the margin gate then lost its competitor (8 expired copies of "Can I return my
     order?" turned a deliberate miss into a hit; 9 returned no candidates). Two changes:
     `vector_search.search()/search_timed()` exclude expired entries inside the Chroma query via a
     metadata filter (FAQ, or `expires_at` in the future; new `include_expired=False` parameter,
     `True` shows everything), and `cache_service.evaluate()` now passes the wider live candidate
     list to `decide_hit()` so live generated entries cannot crowd the runner-up FAQ out of the
     top_k slice either. The returned `candidates` stay trimmed to top_k; the Python expiry check
     stays as a defensive second pass. The live-crowding case was reproduced only with a
     deterministic stubbed candidate list, not on real data.
  - Added 6 tests in `tests/test_step6_gaps.py` (temp index only): stale-FAQ removal, cache
    entries survive a rebuild, search skips expired entries (and `include_expired=True` shows
    them), cache-only search with only expired entries is empty, 9 expired duplicates no longer
    change the "Can I return my order?" outcome, live generated entries do not hide the
    runner-up FAQ. One existing test stub (`test_search_timed.py`) got the new keyword argument.
    Full suite: 209 passed (203 + 6). No real Gemini calls.
  - Left out on purpose: scheduled purging of expired entries, negation for intents beyond
    cancel/return.

- **Day 3 Step 7, page 1 - frontend scaffold + Evaluation Lab built and verified.**
  Layout, dependency list and the FAQ-text lookup were proposed first and user-approved before
  any code. Read the real routes/schemas first; `frontend/src/types/api.ts` mirrors
  `schemas/evaluate.py` and `schemas/cache.py` field for field.
  - *Scaffold:* hand-written (no interactive `create-vite`): Vite 7, `@vitejs/plugin-react` 5,
    TypeScript 5.9, React 19, Tailwind v4 (`@tailwindcss/vite`), Axios, Recharts, with the npm
    override `rollup -> @rollup/wasm-node`. `react-router-dom` and `lucide-react` are deferred until
    a second page or an icon actually needs them. API base URL: `VITE_API_BASE_URL`, default
    `http://localhost:8000` (`frontend/.env.example`).
  - *Page:* a threshold chart (precision and recall lines, plus a reference line at the server
    threshold read from `GET /cache/stats`), one results table (click a row to select), an examples
    panel (false positives / missed-or-wrong-FAQ) with FAQ question text joined in from
    `GET /cache/entries?source=faq`, and run details (conditions + lookup latency). Design tokens
    live in `frontend/src/index.css`; the chart's hex copies are in `src/lib/colors.ts`.
  - *Real numbers only, with three deliberate gaps:* (1) no per-threshold latency, because the
    backend measures lookup latency once per run; (2) no margin-gate value, because neither the
    `/evaluate` response nor `/cache/stats` exposes `min_top_margin` (the page describes the gate in
    words only); (3) no past-runs list, because there is no GET endpoint for `eval_run`, so the page
    shows only runs started from it in the current session.
  - *Verification:* `tsc --noEmit` and `vite build` pass. A real `POST /evaluate` call
    (thresholds `[0.87]`, repetitions 1) returned the shape the types expect: TP 38, FP 8, wrong-FAQ
    hits 3, FN 22, TN 32, precision 0.776 (= 38/(38+8+3)), recall 0.633, hit rate 49.0%. CORS from
    `http://localhost:5173` works. A headless-Edge run (DevTools protocol, script kept outside the
    repo) clicked Run with the default five thresholds and repetitions 1: 5 table rows, both chart
    lines and the server marker rendered, the examples panel opened at 0.85 (nearest tested
    threshold to 0.87), no errors. No Gemini calls.
  - *Side effect, disclosed:* these two verification runs wrote `eval_run id=3` (`[0.87]`) and
    `id=4` (default five thresholds), both repetitions 1. `id=2` is still the decision evidence for
    the locked 0.87 threshold.
  - *Open for page 2 (Chat Playground):* `ChatResponse` has no `negation_blocked` or
    `margin_blocked` field (`negation_blocked` is only logged, `margin_blocked` is not exposed), so
    showing those flags needs a backend schema change, and a cache miss calls real Gemini. Both need
    a user decision before page 2 is built.
  - Known, left as is: the production bundle is about 740 kB (Recharts); no code-splitting yet.

- **Day 3 Step 7, before page 2 - read-only lookup endpoint added for the Chat Playground.**
  User decisions ("go ahead" on the proposal): (1) show the negation and margin flags, (2) never
  trigger real Gemini calls implicitly. `POST /api/v1/chat` was left unchanged. Instead a new
  `POST /api/v1/cache/lookup` (`routes/cache.py`, schemas `LookupRequest`/`LookupResponse` in
  `schemas/cache.py`, request validation shared with `/chat`) runs exactly the lookup `/chat` starts
  with (`cache_service.lookup`) and stops there: **no Gemini call, no write-back of a generated entry**.
  Request log (changed after the original design, user-approved 2026-12-12): a lookup **HIT** writes
  one `chat`-origin request-log row (background task, same writer and redaction as `/chat`), because
  otherwise Playground hits could never reach Analytics (hits are only ever decided by lookup; only
  misses reach `/chat` via "Ask Gemini"). A lookup **miss writes nothing** (the follow-up `/chat` logs
  it), so each question produces exactly one row. It returns `cache_hit`,
  `answer` and `matched_id` (hit only), `top_similarity` (hit or miss), `threshold`, `min_top_margin`,
  `negation_blocked`, `margin_blocked`, up to 3 `candidates` (id, question, similarity, source,
  category) and `lookup_latency_ms`. The playground will call real `/chat` (Gemini) only from a
  separate explicit "Ask Gemini" action that confirms every time.
  - Tests: `tests/test_cache_lookup_endpoint.py`, throwaway index, Gemini stubbed to raise
    if called: hit, miss, no cache write (stats unchanged), hit logs exactly one `chat` row and the
    analytics summary counts it, miss and blocked lookups log nothing, a flagged (PII) hit is logged
    with `query_text` NULL, flag pass-through, and 422 for blank/over-long queries. All pass.
  - Live check on the real index (read-only): "How can I track my order?" is a hit on FAQ-001
    (0.970); "Can I return my order?" is a miss with `margin_blocked=true` (top 0.892);
    "I can't cancel my order" is a miss at 0.864 with neither flag; generated entries stayed at 0.
  - **Test-suite status, stated plainly:** full suite is 213 passed, 3 failed. The 3 failures are
    in `tests/test_source_filter.py` (`test_unfiltered_search_still_sees_cache_entries`,
    `test_source_cache_returns_only_cache_entries`, `test_evaluate_default_can_hit_a_cache_entry`).
    They also fail on a clean checkout of HEAD `06aa682` without any of this step's changes, with the
    backend server stopped, so they are not caused by the lookup endpoint. Observed: a cache entry
    inserted into the throwaway index is in the collection, and raw Chroma queries find it, but
    `vector_search_service.search()` sometimes does not return it right after the insert (the same
    call returned it in one of my debug runs). Cause not found; the end-to-end "miss, stored, next ask
    is a hit" test in `test_cache_endpoints.py` passes. Needs its own investigation before Step 8.

- **Day 3 Step 7, page 2 - Chat Playground built and verified.** Layout approved up front (header
  nav for the two pages via `react-router-dom`; a 500-char-limited textarea with a live counter
  and a "Check cache" button, Enter submits; a verdict line with `lookup_latency_ms`; a reason
  line built only from real response flags; a 0.70-1.00 similarity gauge; up to 3 candidates; the
  cached answer on a hit; an explicitly-confirmed "Ask Gemini" action on a miss only). Data source
  decisions were made explicit before any code: `POST /cache/lookup` (read-only, no Gemini, no
  write-back, no request-log row) drives everything except the one "Ask Gemini" action, which is
  the only thing in this page allowed to call the real `POST /chat`.
  - *Before any UI code:* read `backend/app/schemas/cache.py`'s `LookupResponse` and
    `backend/app/schemas/chat.py`'s `ChatResponse` directly and mirrored both field-for-field into
    `frontend/src/types/api.ts` (`LookupRequest`/`LookupCandidate`/`LookupResponse`,
    `ChatRequest`/`ChatResponse`, plus `MAX_QUERY_CHARS = 500` copied from the backend constant of
    the same name) - nothing inferred or renamed. Also read `/mnt/skills/public/frontend-design/SKILL.md`
    before writing any component, and reused page 1's established tokens and type pairing
    (Newsreader + Public Sans, the `paper`/`ink`/`muted`/`rule`/`good`/`bad` palette in
    `src/index.css`) rather than making new design choices - page 2 is a continuation of the same
    visual system, not a fresh brief.
  - *New dependency, as approved:* `react-router-dom` (`npm install react-router-dom --include=dev`,
    the `--include=dev` flag needed because `NODE_ENV=production` in this shell otherwise skips
    devDependencies - same gotcha as the original scaffold). Nothing else new: no `lucide-react`,
    no icons, no new backend code - page 2 only consumes the already-existing `POST /cache/lookup`
    and `POST /chat`.
  - *Files:* `src/pages/ChatPlayground.tsx` (page), `src/components/SimilarityGauge.tsx` (the
    0.70-1.00 gauge: a threshold tick, a good/bad marker at `top_similarity`, and a `◄` off-scale
    indicator when `top_similarity < 0.70`), `src/App.tsx` (header `NavLink`s to `/` and `/chat`,
    `<Routes>`), `src/main.tsx` (wrapped in `<BrowserRouter>`), plus the `types/api.ts` and
    `services/api.ts` additions (`lookupCache()`, `askGemini()` - the latter explicitly commented
    as "only call from a user-confirmed action").
  - *The reason line, exactly as specified:* built only from flags the backend actually returned -
    hit (`matched_id`, `top_similarity`), `negation_blocked`, `margin_blocked` (showing
    `min_top_margin`), or "top similarity below threshold" - with no similarity-gap arithmetic of
    this page's own, even though the candidate list would technically allow computing one.
  - *Ask Gemini flow:* the button alone makes no network call. Clicking it reveals an inline
    confirmation box (not a modal) stating plainly that it sends the question to Gemini, may store
    the answer in the real cache and request log, and that the free tier allows 15 requests per
    minute; only "Confirm and ask Gemini" calls the real `POST /chat`. This was never clicked
    during this task's own verification.
  - *Verification, no Gemini calls made:* `npm run build` (`tsc --noEmit && vite build`) passed
    clean. Direct `POST /cache/lookup` calls against the real backend/real index confirmed the
    three required states: a hit ("How can I track my order?" -> FAQ-001 at 0.970), a
    margin-blocked miss ("Can I return my order?" -> top candidate FAQ-012 at 0.892 clears the
    0.87 threshold but leads FAQ-006 (0.890) by only ~0.002, under the 0.010 margin, so
    `margin_blocked=true`), and a plain below-threshold miss ("What is the airspeed velocity of an
    unladen swallow?" -> top FAQ-026 at 0.842, under 0.87, both flags false). A throwaway headless
    Edge run (CDP over Node 24's native `fetch`/`WebSocket`, no npm packages, script kept outside
    the repo in `C:\Temp\dc_screenshot\`, the same approach page 1 used) drove the real dev server
    at `localhost:5173/chat` for each of the three queries above - filled the textarea via the
    native `HTMLTextAreaElement` value setter plus an `input` event (so React's controlled state
    picks it up), called `form.requestSubmit()`, waited for the verdict text, and screenshotted.
    All three rendered correctly and matched the direct-API numbers above (hit: green marker near
    1.00 with the cached answer shown; margin-blocked miss: green marker - `top_similarity` is
    above the threshold tick - with the margin reason line and the "Ask Gemini" section instead of
    an answer; plain miss: red marker left of the threshold tick with the below-threshold reason
    line). The "Ask Gemini" button was never clicked in this verification; no real Gemini call was
    made and nothing was written to the real cache or request log.
  - *Process cleanup, a Windows note for next time:* stopping the backend/frontend dev servers and
    the headless Edge instance by the PID `start_process` reported did not work - that PID is a
    PowerShell wrapper, not the process actually holding the port. Found the real PID per port
    (`Get-NetTCPConnection -LocalPort <port> -State Listen`), confirmed each one with `Get-Process`
    before stopping it, and stopped exactly those PIDs - no command-line or image-name matching
    used, per this session's explicit instruction not to repeat that mistake.
  - *Left out on purpose, matching the approved layout exactly:* no session history across
    lookups, no extra fields beyond what was specified, no computed similarity-gap display.

- **Day 3 Step 7, page 3 - Analytics dashboard built; verified in the empty state only.** Layout
  user-approved before code. Route `/analytics`, third nav link. It reads only
  `GET /analytics/summary` (new `AnalyticsSummaryResponse` type and `getAnalyticsSummary()`) and
  `GET /cache/stats` (existing type and `getCacheStats()` reused). Manual Refresh, no polling, no
  derived numbers, no new dependency, no backend change. Null fields render as "n/a"; stages with
  a null latency are left out of the bar chart and listed as "n/a" below it. When
  `total_requests` is 0, the traffic, latency and token sections are replaced by a pointer to the
  Chat Playground's "Ask Gemini"; cache content still shows.
  - Verification: `npm run build` passed. The real endpoints returned `total_requests: 0` and
    30 total / 30 FAQ / 0 generated / 0 expired entries, threshold 0.87, TTL 86400, and the
    headless Edge screenshot matched, including after Refresh, with no console errors.
  - **Not verified visually:** the populated view (traffic cards, latency chart and list, token
    cards), because no `origin="chat"` request has been logged. No Gemini call was made and no
    log row was added or removed to force it. Check it after the first real "Ask Gemini".
    **Update 2026-12-12:** the populated view now exists (real `chat` rows are in the log), and
    the "Expired entries" card is in the Cache content section at the bottom of the page.

- **Day 3 Step 7, page 4 - Cache Explorer built and verified (no backend change).** Layout
  user-approved before code. Route `/cache`, fourth nav link. One list call
  (`GET /cache/entries?source=all`, new `getCacheEntries()`; `getFaqEntries()` now reuses it) plus
  `GET /cache/stats` for four count cards (total, FAQ, generated, expired). A source filter
  (All / Generated / FAQ) and a text search over id, question, answer and category, both applied
  in the browser (the backend has no search endpoint; the page says so). Table columns: id,
  question and answer (long answers collapse behind "Show full answer"), source, created, expires
  (local time, from epoch seconds; FAQ rows show "n/a" / "Never"; expired rows get an "Expired"
  marker), actions. Generated rows get Delete with an inline confirm that names the id; FAQ rows
  show "Protected" (the backend would answer 403). "Clear generated entries" has an inline
  confirm that states how many entries go and that FAQs are kept. After either action the page
  reloads and shows a status line; errors use `describeError`. New API helpers
  `deleteCacheEntry()` and `clearCache()`, new types `DeleteEntryResponse`, `ClearCacheResponse`,
  `CacheSourceFilter`, new formatter `fmtTimestampOrNA()`. No new dependency.
  - Verification: `npm run build` passed. Against the real backend, headless Edge loaded the
    page (31 rows = 30 FAQ + 1 generated; created/expires times matched the entry's real epoch
    timestamps), the Generated filter showed 1 row, search "order status" showed 2 rows and a
    nonsense search showed the empty state, the Delete confirm named `CACHE-e4aecbbe361b`, and the
    Clear confirm said "Remove all 1 generated entry? FAQ entries are kept." No console errors.
    The browser only made GET requests.
  - **Not verified in the browser:** the confirmed Delete and confirmed Clear. They would remove
    the one real generated cache entry, so the confirm buttons were never clicked. The endpoints
    themselves are covered by `tests/test_cache_endpoints.py` (throwaway index).

## Project goal

Build a small, reliable, measurable semantic caching layer for an AI-powered e-commerce FAQ chatbot in **3 days**.

The system should recognize when a new question has the same meaning as a previously answered question and return the cached answer instead of making another LLM API call.

Example:

- Cached: "How can I track my order?"
- New query: "Where can I check my parcel status?"

These may be equivalent and eligible for a cache hit.

But similar wording does not always mean equivalent intent:

- "Can I cancel my order?"
- "I cannot cancel my order."

The system must avoid unsafe or incorrect matches. The central engineering challenge is balancing cache reuse against false-positive matches.

The project should demonstrate:
- Multilingual sentence embeddings
- Vector indexing and similarity retrieval
- Cache hit/miss logic
- Threshold selection and evaluation
- FastAPI backend development
- LLM integration
- TTL and cache invalidation
- Performance measurement
- React + TypeScript frontend integration

## Collaboration contract

The AI coding assistant is my senior backend engineer and GenAI mentor. Help me implement the project incrementally. I want to understand the code and be able to explain the design in interviews.

**Work in small, verifiable steps.**
- Give complete code for each task, with exact file paths.
- Give Windows-compatible commands.
- Explain what each component does and why it exists.
- Do not generate the entire repository in one response.
- After each task, provide commands to run and test it.
- Wait for me to share output or confirm success before continuing.
- Debug the actual error before proposing broad rewrites.
- Do not add technologies or features without a clear reason.
- Keep a running list of completed tasks, pending tasks, and known issues.

**Human judgement is required for specific decisions.** Do not silently decide or fabricate:
- Whether evaluation examples are genuinely semantically equivalent
- Whether dataset labels are correct
- Whether a false-positive match is acceptable
- Which precision/recall trade-off is appropriate
- Whether a caching policy is safe for the intended chatbot
- Which benchmark claims can be published

When my judgement is needed:
1. Explain the decision in plain language.
2. Show the relevant examples or measured data.
3. Give your recommendation and reasoning.
4. Ask one clear question.
5. Stop and wait for my answer.

Generate drafts and candidate labels, but ask me to review them before treating them as ground truth. Never change labels merely to improve metrics.

Never ask me to paste API keys or other secrets into chat. Tell me how to configure them locally in `.env`.

## Technology stack

Use this stack unless a change is necessary. Explain and get approval for material changes.

### Backend
- Python 3.11 or 3.12
- FastAPI
- Pydantic
- Uvicorn

### Embeddings and vector search
- Sentence Transformers
- Model: `intfloat/multilingual-e5-small` (switched from `paraphrase-multilingual-MiniLM-L12-v2`
  on Day 1 - see decision log)
- PyTorch
- ChromaDB (`chromadb`), persistent SQLite-backed client
- NumPy

Use normalized embeddings and ChromaDB's cosine-similarity search so similarity scores map
directly to cosine similarity for normalized vectors. This model requires `"query: "` /
`"passage: "` text prefixes (see decision log) - FAQ/document text uses the passage prefix,
user queries use the query prefix. Start with exact search; the dataset is small.

### LLM
- Google Gemini API
- Current Python SDK: `google-genai`
- API key loaded from an environment variable
- Never hardcode or commit credentials

### Storage
- SQLite for request logs and evaluation results
- ChromaDB (persistent, SQLite-backed client) for the initial cache and its metadata — this
  collapses the vector index and the metadata store into one component
- Redis is optional if time permits; it must not delay core functionality

### Frontend
- React
- TypeScript
- Vite
- Tailwind CSS
- Axios
- Recharts
- React Router
- Lucide React

Do not use Streamlit. Do not introduce Django: FastAPI is the Python API backend and React is the frontend.

### Testing and development
- Pytest
- HTTPX
- Pandas
- Scikit-learn
- Git and GitHub

Docker and Locust are optional and lower priority than correctness and evaluation.

## Dataset

### FAQ corpus

Create 30 original e-commerce support FAQs, approximately five in each category:
1. Order tracking
2. Order cancellation
3. Returns
4. Refunds
5. Payments
6. Delivery and shipping

Each record should include:
- `faq_id`
- `category`
- `canonical_question`
- `answer`
- `language`
- `cache_eligible`

Answers must be consistent, clear, and generic. Avoid customer-specific information or promises that depend on a real merchant's policy. Clearly label the corpus as a synthetic demonstration dataset.

### Evaluation queries

Create 100 labelled queries:
- 60 positive paraphrases that should match one of the FAQs
- 40 negative queries that should not match the corresponding FAQ

Include English, Hindi, and Hinglish. Include hard negatives involving negation, contradictory intent, and similar wording with different meanings.

Each record should include:
- `query_id`
- `query_text`
- `expected_faq_id` (null for negative examples where appropriate)
- `expected_match` (positive or negative)
- `category`
- `language`

Do not use evaluation queries as canonical FAQ entries. Keep the FAQ corpus frozen during controlled evaluation.

**Human review gate:** Present FAQs and evaluation queries in manageable batches. Ask me to approve/correct answers and labels before using them as ground truth.

## High-level request flow

1. Receive a user question.
2. Perform lightweight normalization and safety checks.
3. Generate a multilingual embedding.
4. Search the vector index for the top candidates.
5. Apply the configured similarity threshold and safety checks.
6. If a safe match exists, return the cached answer and log a cache hit.
7. Otherwise, call Gemini, return the generated answer, and cache it only if eligible.
8. Record relevant request and performance metadata.

### Cache hit behaviour
- Return the stored answer.
- Report `cache_hit: true`.
- Include the similarity score and matched entry ID in the API response.
- Record lookup latency and total response latency.
- Do not call the LLM.

### Cache miss behaviour
- Call Gemini.
- Handle provider errors and timeouts.
- Return the generated answer.
- Store the question, answer, embedding, and metadata only if eligible.
- Report `cache_hit: false`.
- Record LLM latency and total response latency.

### Cache safety
Do not cache personal or user-specific data, including:
- Names, email addresses, phone numbers
- Order IDs or customer-specific order details
- Payment or transaction information
- Sensitive or uncertain responses

Use TTL and support deletion/invalidation. If tenant separation is implemented, tenant scope must be applied during retrieval, not merely after a match is returned.

A simple negation guard is only a first-level safeguard. Do not claim it solves all contradictions. Test its limitations and document them.

## Backend implementation requirements

Implement in this order.

### 1. Embedding service
- Load the multilingual Sentence Transformer model once at application startup.
- Generate embeddings for FAQ questions and incoming queries.
- Normalize embeddings.
- Return vectors suitable for ChromaDB (normalized float vectors).

### 2. Vector search service
- Create a ChromaDB persistent collection for FAQ/cache embeddings.
- Add FAQ/cache embeddings.
- Retrieve top three candidates.
- Return IDs and similarity scores.
- Use stable record IDs as ChromaDB document IDs, so there is no separate row-position mapping to
  maintain (unlike a raw FAISS index).
- Handle an empty index and deleted/expired entries correctly.

### 3. Cache service
Implement:
- Lookup
- Threshold validation
- Hit/miss handling
- Insert
- TTL/expiry
- Delete
- Clear
- Invalidation

Make the threshold configurable through application settings. Avoid scattering hardcoded threshold values throughout the code.

### 4. Safety and negation checks
Implement a deliberately modest first-level negation/contradiction guard. Add tests for examples such as:
- "Can I cancel my order?"
- "I cannot cancel my order."
- "Can I return my order?"
- "I cannot return my order."

Explain known limitations. Do not represent keyword-based checks as a complete natural-language understanding solution.

### 5. Gemini service
- Use `google-genai`.
- Generate answers only on cache misses.
- Use a controlled system instruction for a generic e-commerce FAQ assistant.
- Handle timeouts, rate limits, and provider errors.
- Keep secrets in environment variables.

### 6. FastAPI endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/chat` | Submit a question and receive an answer |
| GET | `/api/v1/cache/stats` | Retrieve cache statistics |
| GET | `/api/v1/cache/entries` | List cached entries |
| DELETE | `/api/v1/cache/entries/{id}` | Delete one cache entry |
| POST | `/api/v1/cache/clear` | Clear the cache |
| POST | `/api/v1/evaluate` | Run the evaluation dataset |
| GET | `/api/v1/health` | Health check |

Use Pydantic schemas, sensible status codes, input validation, and error handling. Expose interactive API documentation through FastAPI.

## Frontend requirements

Build a clean, responsive developer dashboard with four sections.

### 1. Chat Playground
- Question input
- Chatbot answer
- Clear HIT/MISS status
- Similarity score
- Response latency
- Matched FAQ/cache entry
- Distinguish cached answers from newly generated answers

### 2. Cache Explorer
- Cached questions and answers
- Cache entry ID
- Creation and expiry timestamps
- Delete individual entries
- Clear cache
- Basic search/filter

### 3. Analytics Dashboard
Display actual backend-derived values:
- Total requests
- Cache hit rate
- Cache hits and misses
- LLM calls avoided
- Average response latency
- P95 response latency
- Token usage/savings only when actual usage data is available
- False-positive matches from evaluation

Use Recharts. Do not invent or hardcode performance metrics.

### 4. Evaluation Lab
- Run the 100-query evaluation set
- Compare thresholds
- Display precision, recall, hit rate, and false-positive count
- Show examples of correct and incorrect matches
- Display the active threshold

Use Axios to communicate with FastAPI. Define TypeScript types for API requests and responses.

## Evaluation and benchmarking

This is a core deliverable, not an optional finishing task.

Evaluate these thresholds:
- 0.75
- 0.80
- 0.85
- 0.90
- 0.95

For each threshold calculate:
1. Precision
2. Recall
3. Cache hit rate
4. False-positive count
5. Average latency
6. P95 latency

Compare:
- Direct LLM response without semantic caching
- Cache-assisted response

Measure where possible:
- LLM calls made
- LLM calls avoided
- Average and P95 latency
- Actual token usage and estimated token savings

Benchmarking rules:
- Load the embedding model before timing requests.
- Separate embedding/search latency from LLM generation latency.
- Do not compare a warm cache against a cold direct-LLM run without explaining the methodology.
- Repeat measurements where practical.
- Document hardware, model, dataset size, threshold, and test conditions.
- Do not invent or exaggerate performance improvements.
- Report limitations and uncertainty.

**Human review gate:** Show false-positive and false-negative examples. Ask me whether the examples are correctly labelled and help me reason about whether the issue comes from the threshold, dataset, retrieval, or safety logic. Do not automatically relabel data to improve scores.

## Suggested repository structure

Keep the initial implementation simple; adapt this structure only when needed.

```text
semantic-cache/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   └── routes/
│   │   ├── core/
│   │   │   └── config.py
│   │   ├── services/
│   │   │   ├── embedding_service.py
│   │   │   ├── vector_search.py
│   │   │   ├── cache_service.py
│   │   │   └── llm_service.py
│   │   ├── schemas/
│   │   ├── database/
│   │   └── utils/
│   ├── data/
│   │   ├── faqs.json
│   │   └── evaluation_queries.json
│   ├── evaluation/
│   │   └── benchmark.py
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── services/
│       ├── types/
│       └── App.tsx
├── README.md
└── .gitignore
```

## Three-day implementation plan

### Day 1 — Semantic search and cache core

**Goal:** Make semantic matching work independently of the frontend and LLM.

1. Set up the repository and Python environment.
2. Install and verify dependencies.
3. Draft the 30 FAQs and 100 evaluation queries.
4. Review dataset content and labels with me.
5. Load the multilingual embedding model.
6. Generate and normalize embeddings.
7. Build the ChromaDB collection.
8. Implement top-three similarity retrieval.
9. Implement configurable threshold logic.
10. Implement cache hit/miss behaviour.
11. Add the basic negation guard.
12. Test paraphrases, negatives, and unrelated questions.

**Deliverable:** A working Python semantic cache with repeatable tests.

### Day 2 — API, LLM, and frontend

**Goal:** Build a working end-to-end application.

Backend:
1. Create the FastAPI app.
2. Implement the chat endpoint.
3. Integrate Gemini.
4. Call Gemini only on cache misses.
5. Store only eligible generated responses.
6. Add TTL and invalidation.
7. Add SQLite request/performance logging.
8. Add API tests.

Frontend:
1. Set up React, TypeScript, Vite, and Tailwind.
2. Build layout and navigation.
3. Implement Chat Playground.
4. Implement Cache Explorer.
5. Implement Analytics Dashboard.
6. Connect the frontend to FastAPI.
7. Test the complete request flow.

**Deliverable:** A usable chatbot with React frontend and FastAPI backend.

### Day 3 — Evaluation, fixes, and documentation

**Goal:** Make the project measurable and interview-ready.

1. Run the 100-query evaluation dataset.
2. Evaluate all five thresholds.
3. Calculate precision, recall, hit rate, and false hits.
4. Measure average and P95 latency.
5. Compare direct LLM and cache-assisted execution.
6. Calculate actual LLM calls avoided.
7. Implement the Evaluation Lab.
8. Test TTL and invalidation.
9. Test negation and unrelated questions.
10. Fix critical false-positive issues.
11. Run automated tests.
12. Complete README and architecture diagram.
13. Capture screenshots and record a short demo.
14. Review all reported metrics before publishing.

**Deliverable:** A tested, benchmarked, documented project on GitHub.

## Scope priorities

### Must-have
- Multilingual embeddings
- ChromaDB similarity search
- 30 FAQs and 100 labelled queries
- Configurable threshold
- Cache hit/miss logic
- Basic negation guard
- FastAPI
- Gemini integration
- React + TypeScript frontend
- SQLite logging
- Basic TTL and invalidation
- Threshold benchmarking
- Automated tests
- README and GitHub repository

### Optional if time permits
- Redis for cache metadata/TTL
- Docker
- Locust load testing
- Advanced language detection
- More sophisticated contradiction detection
- Authentication
- Multi-tenant support

If time is tight, prioritize correctness, evaluation, and documentation over optional infrastructure or visual polish. A measured, working vector-search implementation is better than an unfinished system with extra technologies.

## Final deliverables

1. Working GitHub repository
2. React + TypeScript frontend
3. FastAPI backend
4. Multilingual semantic cache
5. Gemini integration
6. FAQ and evaluation datasets
7. Benchmark results across five thresholds
8. Automated tests
9. Architecture diagram
10. README with setup, architecture, evaluation methodology, limitations, and actual results
11. Screenshots and a short demo
12. Interview notes explaining:
    - Why semantic caching?
    - How sentence embeddings work
    - Why ChromaDB for vector storage and similarity search, and why normalize embeddings for cosine similarity?
    - How cosine similarity works
    - How threshold affects precision and recall
    - How cache hits reduce LLM calls
    - How false-positive matches are handled
    - How TTL and invalidation work
    - How performance was benchmarked
    - What the implementation cannot solve

## First response expected from the assistant

Do not generate the whole application immediately.

First:
1. Review this plan.
2. Identify technical inconsistencies or unrealistic expectations in the three-day schedule.
3. Suggest only essential scope changes.
4. Present a concise implementation sequence.
5. Tell me what to install/configure on Windows.
6. Start with **Day 1, Task 1 only**.

Wait for my confirmation before moving to the next task.
