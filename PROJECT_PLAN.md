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
