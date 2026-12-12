# FAQ Semantic Cache

A semantic caching layer for an AI-powered e-commerce FAQ chatbot. It recognizes when a new
question means the same thing as a question it has already answered, and returns the stored
answer instead of paying for another LLM call — while trying hard not to do that for questions
that only *sound* similar.

> **Status:** Day 3 of a 3-session build. Backend (Day 1–2) is complete. All four frontend pages
> are built. Step 8 (this README, final cleanup) is in progress — see **Known Limitations & Open
> Issues** below for the one thing still actively being investigated before this is called done.

## The core problem

Two questions can be worded almost identically and mean opposite things:

- "Can I cancel my order?"
- "I cannot cancel my order."

And two questions can be worded completely differently and mean the same thing:

- "How can I track my order?"
- "Where can I check my parcel status?"

A semantic cache has to tell these apart using nothing but an embedding similarity score and a
handful of cheap heuristics. Most of the engineering effort in this project went into measuring
*how well* that actually works, not just making a demo that looks like it works.

## How it works

```
User question
      │
      ▼
Normalize + basic input validation
      │
      ▼
Embed the query (intfloat/multilingual-e5-small, "query: " prefix)
      │
      ▼
ChromaDB similarity search → top-3 candidates (cosine similarity)
      │
      ▼
decide_hit(): threshold gate (≥ 0.87) → negation guard → top-1 vs top-2 margin gate (≥ 0.010)
      │
      ├── HIT  → return the stored answer, no LLM call, log the hit
      │
      └── MISS → call Gemini → return the generated answer
                 → cache it only if cache_eligibility.py says it's safe to reuse
                 → log the miss
```

A textual flow is accurate as of this write-up; a visual architecture diagram is still a pending
Step 8 item, not yet produced.

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic, Uvicorn |
| Embeddings | Sentence Transformers, `intfloat/multilingual-e5-small` |
| Vector search | ChromaDB, persistent SQLite-backed client, cosine similarity |
| LLM | Google Gemini (`google-genai` SDK, `gemini-3.5-flash-lite`) |
| Logs / eval results | SQLite |
| Frontend | React 19, TypeScript, Vite 7, Tailwind v4, Axios, Recharts, React Router |

Two stack choices differ from the original plan, both forced by the same constraint:

- **FAISS → ChromaDB.** Windows Smart App Control blocked FAISS's native `_swigfaiss` binary
  (unsigned, no reputation history) on the dev machine. ChromaDB was verified working and, as a
  bonus, gives native ID-based delete/update and metadata filtering for free — no FAISS-style
  soft-delete workaround needed for TTL/invalidation.
- **`paraphrase-multilingual-MiniLM-L12-v2` → `intfloat/multilingual-e5-small`.** A diagnostic
  against the real 30-FAQ / 100-query dataset found MiniLM's positive/negative similarity
  distributions overlapped across almost the entire 0–1 range — no threshold gave usable recall.
  e5-small is trained specifically for retrieval and gave a real separation (positives
  cluster 0.82–0.95, negatives 0.74–0.90). It requires separate `"query: "` / `"passage: "` text
  prefixes depending on which side of a search is being encoded — implemented as two distinct
  methods (`encode_queries` / `encode_passages`) so this can't be silently mixed up at a call site.

Full reasoning for every material decision — including ones not summarized here — is in
`PROJECT_PLAN.md`'s decision log, written chronologically as the decisions were made.

## Features

**Chat Playground** — ask a question, see HIT/MISS, similarity score on a 0.70–1.00 gauge, which
flag (if any) blocked a borderline match, latency, and the matched candidate. A cache miss only
calls Gemini after an explicit, named confirmation — nothing in this page calls the real LLM API
silently.

**Evaluation Lab** — run the 100-query labelled evaluation set against one or more similarity
thresholds, see precision/recall/hit-rate per threshold on a chart, inspect individual false
positives and missed matches, and see the currently-active server threshold marked on the chart.

**Analytics** — real backend-derived traffic, latency and token numbers (total requests, hit
rate, avg/P95 latency, cache content breakdown). Nothing here is computed client-side or
hardcoded; a stage with no data renders as "n/a" rather than a fabricated zero.

**Cache Explorer** — browse every cache entry (FAQ and generated), filter by source, search by
text, inspect timestamps, delete a generated entry or clear all generated entries. FAQ entries
are read-only (protected).

## Getting started (Windows)

### Prerequisites
- Python 3.11 or 3.12
- Node.js (tested on v26) and npm
- A Gemini API key ([Google AI Studio](https://aistudio.google.com/))

### Backend

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # then edit .env and add your real GEMINI_API_KEY
$env:PYTHONUTF8="1"      # needed if you'll print Hindi/Hinglish text
python -m uvicorn app.main:app --port 8000
```

The API docs are then at `http://localhost:8000/docs`. The embedding model loads lazily on the
first request (a few seconds) — this is expected, not a hang.

### Frontend

```powershell
cd frontend
copy .env.example .env   # default VITE_API_BASE_URL=http://localhost:8000 is fine for local use
npm install --include=dev   # --include=dev matters if NODE_ENV=production is set in your shell
npm run dev
```

Open `http://localhost:5173` — not `127.0.0.1`; Vite's dev server listens on IPv6 only in this
setup.

### Running tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

Tests use an isolated, throwaway ChromaDB index (`isolated_faq_index` fixture) — they never read
or write the real `backend/data/chroma_db`, and make no real Gemini calls.

## API reference

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/chat` | Ask a question; cache lookup first, Gemini only on a miss |
| POST | `/api/v1/cache/lookup` | Read-only cache lookup — no Gemini call, no write-back |
| GET | `/api/v1/cache/stats` | Cache size, threshold, TTL |
| GET | `/api/v1/cache/entries` | List cache entries (filter by source) |
| DELETE | `/api/v1/cache/entries/{id}` | Delete one generated entry (FAQ entries are protected) |
| POST | `/api/v1/cache/clear` | Clear all generated entries (FAQs are kept) |
| POST | `/api/v1/evaluate` | Run the 100-query evaluation set at one or more thresholds |
| GET | `/api/v1/analytics/summary` | Real traffic/latency/token numbers from request logs |
| GET | `/api/v1/health` | Health check |

## Dataset

- **30 FAQs**, synthetic e-commerce support content (not a real merchant's policies), ~5 per
  category across order tracking, cancellation, returns, refunds, payments, and delivery.
- **100 labelled evaluation queries**: 60 positive paraphrases, 40 negatives (including
  deliberate hard negatives — negation, contradictory intent, similar wording with different
  meaning). Mixed English, Hindi, and Hinglish (positives: 30 en / 15 hi / 15 hinglish;
  negatives: 28 en / 8 hi / 4 hinglish).

The evaluation set is kept separate from the FAQ corpus and was not used to build it.

## Evaluation methodology & real results

All numbers below are from actual runs against the real index and dataset — none are estimated.

**Five-threshold sweep** (`eval_run id=1`, 100 queries, 3 repetitions, before the margin gate
existed):

| Threshold | Precision | Recall | Hit rate |
|---|---|---|---|
| 0.75 / 0.80 | 0.495 | 0.800 | 97.0% |
| 0.85 | 0.603 | 0.733 | 73.0% |
| 0.87 | 0.712 | 0.700 | 59.0% |
| 0.90 | 0.897 | 0.433 | 29.0% |
| 0.95 | 1.000 | 0.017 | 1.0% |

No single plan-suggested threshold was a clean win. **0.87 was locked in** as the best available
balance of precision and recall.

**Final configuration, after adding a top-1-vs-top-2 margin gate** (`min_top_margin = 0.010`,
added specifically to stop a handful of wrong-topic hits caused by e5-small's compressed score
range — see `PROJECT_PLAN.md` for the full root-cause writeup):

| | Before margin gate | After margin gate |
|---|---|---|
| Precision | 0.712 | 0.776 |
| Recall | 0.700 | 0.633 |
| Hit rate | 59.0% | 49.0% |
| Wrong-FAQ hits | 6 | 3 |

The margin gate trades a small amount of recall (4 correct hits lost) for a larger reduction in
wrong-topic hits (7 removed). This trade-off was tuned in-sample on the same 100 queries and is
noted as such, not presented as a validated general result.

**Direct-LLM vs. cache-assisted, real Gemini calls** (n=20, a fixed stratified sample — not a
random sample — 10 hit-labelled / 10 miss-labelled):

| | Cache-assisted | Direct LLM (no cache) |
|---|---|---|
| Hit-labelled queries, avg latency | 52 ms | 2,404 ms |
| Miss-labelled queries, avg latency | 2,597 ms | 2,891 ms |

Hit-labelled queries were roughly **46× faster** and made **zero LLM calls instead of ten**.
Miss-labelled queries were comparable either way, since both paths make exactly one real Gemini
call — the cache lookup itself only adds ~30–45 ms. Measured (not estimated) token usage on the
10 avoided calls: 1,772 tokens total, ~177 tokens/query.

**Caveat, stated plainly and not dropped here:** n=20 is a small, deliberately stratified sample
chosen to guarantee both hit and miss cases were measured — it is not a random sample of real
traffic, and no precision/recall-style percentage should be generalized from it the way the
100-query evaluation numbers above can be.

## Known limitations & open issues

Several things were investigated, measured, and deliberately left as documented limitations
rather than "fixed" with narrow, overfit logic. Full investigation detail for each is in
`PROJECT_PLAN.md`'s decision log.

- **A handful of queries describe scenarios the 30-FAQ corpus genuinely doesn't cover** (e.g.
  withdrawing an already-submitted return, changing a delivery address after ordering). These
  land on a topically-adjacent FAQ via word overlap, not real topical match. A narrow keyword
  guard was considered and rejected as overfitting to this specific eval set.
- **Hindi and Hinglish retrieval is measurably weaker than English.** Hindi (Devanagari) is
  mostly a score-offset problem (right FAQ usually ranked first, just under threshold).
  Hinglish is a genuine retrieval problem — romanized function words carry little signal for
  e5-small, so English loanwords dominate ranking. A larger multilingual model would likely help
  but was not tested (would invalidate the locked threshold/margin calibration).
  Recall is roughly 63% (Hindi/Hinglish combined) vs. 77% (English) before the margin gate.
- **Near-miss context (shown to Gemini on some misses) is a noisy signal.** Only about a third of
  the near-miss contexts offered in the 0.82–0.87 band are actually topically relevant; the
  remainder are not, with no cheap numeric way found to separate the two groups. Gemini is
  instructed to use the context only if genuinely relevant, and a small real-Gemini-call
  sub-test (n=4) found it did so correctly in every case tested — but n=4 does not resolve this
  generally.
- **Open, under active investigation (not yet fixed):** 3 of 216 automated tests
  (`backend/tests/test_source_filter.py`) fail intermittently. Root-caused to ChromaDB's local
  HNSW approximate search occasionally not surfacing a point that was upserted moments earlier
  into a freshly-built collection — confirmed by hand-computing the cosine similarity of the
  stored embedding directly (it scores correctly, rank 1 of the collection) while the ANN
  `query()` call sometimes doesn't return it at all. It is a genuine flake (repeated runs of the
  same test file both failed and passed cleanly with no code changes), not a deterministic logic
  bug in this project's filtering or embedding code. A fix approach has been scoped but not yet
  applied.

## Project structure

```
FAQ-semantic-cache/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/routes/          # chat, cache, analytics, evaluate, health
│   │   ├── core/config.py       # similarity_threshold, min_top_margin, TTL, model names
│   │   ├── services/            # embedding, vector_search, cache_service, llm_service, ...
│   │   ├── schemas/
│   │   └── database/
│   ├── data/                    # faqs.json, evaluation_queries.json, chroma_db/ (gitignored)
│   ├── evaluation/               # benchmark engine + tracked real run outputs
│   ├── scripts/                  # one-off build/benchmark/verification scripts
│   └── tests/                    # pytest, isolated fixtures only
└── frontend/
    └── src/
        ├── pages/                # EvaluationLab, ChatPlayground, Analytics, CacheExplorer
        ├── components/           # charts, gauge, tables
        ├── services/api.ts       # Axios client
        └── types/api.ts          # mirrors backend schemas field-for-field
```

## What's left (Day 3, Step 8)

- Resolve the `test_source_filter.py` flake above.
- Commit the currently-uncommitted frontend work (pages 3–4, the lookup-hit logging change, and
  documentation).
- Screenshots / short demo recording.
- A visual architecture diagram.

## Acknowledgements

The FAQ corpus and evaluation queries are an original, synthetic dataset written for this
project — they do not represent any real merchant's actual policies and shouldn't be treated as
one.
