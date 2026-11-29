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

    # Embeddings / vector search
    embedding_model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"
    similarity_threshold: float = 0.85

    # Cache
    cache_ttl_seconds: int = 86400


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (loaded once per process)."""
    return Settings()


settings = get_settings()
