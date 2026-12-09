"""FastAPI application entrypoint.

Loads the embedding model and FAQ index once at startup (not per-request -
the project plan requires this for both correctness and fair latency
benchmarking later). Routers are added under the API prefix.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import analytics, cache, chat, evaluate, health
from app.services.embedding_service import embedding_service
from app.services.faq_index_service import faq_index_service

API_PREFIX = "/api/v1"

app = FastAPI(title="FAQ Semantic Cache", version="0.1.0")

# Allow the Vite dev server (and any localhost port during development) to
# call this API. Tightened later if this ever moves beyond local dev.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    # Force the embedding model to load now, not on the first request -
    # this matters both for correctness (no cold first-request latency
    # spike) and for Day 3's benchmarking rule: "load the embedding model
    # before timing requests."
    embedding_service.encode_queries(["warmup"])
    faq_index_service.get_collection()


app.include_router(health.router, prefix=API_PREFIX)
app.include_router(chat.router, prefix=API_PREFIX)
app.include_router(cache.router, prefix=API_PREFIX)
app.include_router(analytics.router, prefix=API_PREFIX)
app.include_router(evaluate.router, prefix=API_PREFIX)
