"""Centralized application settings, loaded from environment variables / .env.

Keeping all configurable values here (instead of scattering magic numbers through
the codebase) is what lets us change the similarity threshold, TTL, or model name
in one place - this is the "configurable threshold" requirement from the project plan.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # LLM
    gemini_api_key: str = ""
    # "gemini-2.5-flash" (the plan's original assumption) and "gemini-2.0-flash"
    # are both retired as of this session - confirmed live against the actual
    # API, which pointed to this replacement. Not a judgement call, just
    # following what the provider currently serves.
    gemini_model_name: str = "gemini-3.5-flash-lite"

    # Embeddings / vector search
    # intfloat/multilingual-e5-small, not the plan's original MiniLM model - see
    # PROJECT_PLAN.md decision log (Day 1): MiniLM and mpnet both gave unusable
    # similarity separation on the real eval set; e5-small gave a genuinely
    # usable precision/recall curve.
    embedding_model_name: str = "intfloat/multilingual-e5-small"
    # FINAL (confirmed Day 3 Step 3, user decision, eval_run id=2 on the real
    # data/chroma_db): precision 0.712, recall 0.700, hit rate 59.0% - the best
    # balance across the five plan thresholds (0.75/0.80/0.85/0.90/0.95) plus
    # this one. See HANDOFF.md's "Step 3" section for the full table and the
    # FP/FN review that went with it.
    similarity_threshold: float = 0.87
    # Day 3 Step 4(b) (user-approved): a hit must also lead the best competing
    # FAQ by at least this much cosine similarity, otherwise it is treated as
    # ambiguous and falls through to the LLM. e5-small squashes scores into a
    # narrow band, so right-vs-wrong FAQs often differ by ~0.01. 0.010 was
    # chosen in-sample on the 100-query set (see PROJECT_PLAN.md decision log);
    # set to 0.0 to disable. Applies to FAQ-vs-FAQ comparisons only.
    min_top_margin: float = 0.010

    # Cache
    cache_ttl_seconds: int = 86400
    # Task 5: whether the chat endpoint writes eligible Gemini answers back
    # into the cache. Day 3's controlled evaluation must set this to False
    # (CACHE_STORE_GENERATED=false) so the eval queries don't insert entries
    # and break the "FAQ corpus stays frozen during evaluation" rule.
    cache_store_generated: bool = True

    # Task 7: SQLite request/performance log. A relative path is resolved
    # against the backend/ directory (not the current working directory), so
    # uvicorn, scripts, and tests all agree on where the file lives.
    request_log_db_path: str = "data/request_log.db"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (loaded once per process)."""
    return Settings()


settings = get_settings()
