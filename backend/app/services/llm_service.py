"""Gemini LLM service: generates answers on cache misses.

Only called from the chat route's miss path (cache_service already decided
there is no safe cached hit). Uses a module-level genai.Client singleton -
one client per process, same pattern as faq_index_service's ChromaDB client
and embedding_service's model singleton.

Near-miss context-assisted fallback (see PROJECT_PLAN.md's decision log):
on a genuine miss, ThresholdDecision.candidates still holds the full ranked
list, not just the pass/fail outcome. If the best candidate missed the hit
threshold only narrowly, its answer is passed to Gemini as background
context so it can give a hedged reply instead of a context-free one.

NOT handled here (by design, confirmed with the user): candidates that
*clear* the hit threshold on topically-wrong matches (e.g. the FAQ-026
"who delivers faster" case) are a separate, already-documented false-positive
problem (see HANDOFF.md) - they never reach this module, because
cache_service.evaluate() calls them hits. Fixing that is a retrieval/guard
change, not an LLM-service concern, and is parked for Day 3.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from google.genai import Client, types

from app.core.config import settings
from app.services.vector_search import SearchResult

# PROVISIONAL - not yet confirmed with the user as a final value, same as
# the main similarity_threshold started out. A candidate that misses the
# hit threshold but lands within this margin of it is treated as a "near
# miss": close enough that its answer is worth offering as hedge context,
# but not close enough to trust as a direct hit. 0.05 is a first guess
# (threshold 0.87 -> near-miss band is 0.82-0.87), not a tuned value.
NEAR_MISS_MARGIN = 0.05

_SYSTEM_INSTRUCTION = (
    "You are a customer support assistant for a quick-commerce e-commerce app. "
    "Answer only questions about orders, order tracking, cancellations, returns, "
    "refunds, payments, and delivery/shipping. "
    "Give short, generic, policy-consistent answers - never invent a specific "
    "order status, order ID, refund amount, delivery time, or any customer- "
    "specific detail you were not given. "
    "If a question is outside e-commerce support, asks you to compare against "
    "a specific competitor, or needs information you don't have, say so "
    "briefly instead of guessing. "
    "Keep answers to 2-3 sentences."
)

_NEAR_MISS_PREFIX = (
    "The user's question didn't exactly match a known FAQ, but a related one "
    "exists. Use it as background only if it's genuinely relevant to the "
    "question - don't claim it directly answers something it doesn't.\n"
    "Related FAQ question: {question}\n"
    "Related FAQ answer: {answer}\n\n"
    "User's actual question: {query}"
)


@dataclass
class LLMAnswer:
    """Result of one Gemini call attempt on a cache miss."""

    answer: str | None
    used_near_miss_context: bool
    near_miss_id: str | None
    error: str | None
    """Set (and `answer` left None) on a provider error or timeout - the
    route decides what user-facing fallback text to show; this module just
    reports what happened.
    """
    latency_ms: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    """Provider-reported usage (Task 7), straight from the response's
    usage_metadata. None when the call failed or the provider reported none -
    never estimated."""


class LLMService:
    """Thin wrapper around the Gemini client - one client per process."""

    def __init__(self) -> None:
        self._client: Client | None = None

    def _get_client(self) -> Client:
        if self._client is None:
            self._client = Client(api_key=settings.gemini_api_key)
        return self._client

    def _pick_near_miss(
        self, candidates: list[SearchResult], threshold: float
    ) -> SearchResult | None:
        """Return the best near-miss candidate, if any.

        Candidates are already ranked highest-similarity-first by
        cache_service.evaluate(). If the top candidate already clears the
        threshold, evaluate() would have made it a hit (negation-guard
        vetoes are the only threshold-passing case that still reaches here
        as a miss) - either way, it isn't a "near" miss, so it's excluded
        rather than treated as near-miss context.
        """
        if not candidates:
            return None
        best = candidates[0]
        if best.similarity >= threshold:
            return None
        if best.similarity >= threshold - NEAR_MISS_MARGIN:
            return best
        return None

    def generate_answer(
        self,
        query_text: str,
        candidates: list[SearchResult],
        threshold: float,
    ) -> LLMAnswer:
        """Call Gemini for a miss, using near-miss context if available.

        Catches provider errors (rate limits, bad requests, server errors)
        and anything else (e.g. network timeouts) - the project plan
        requires handling these, not propagating a 500 to the user for an
        expected failure mode.
        """
        start = time.perf_counter()
        near_miss = self._pick_near_miss(candidates, threshold)

        if near_miss is not None:
            prompt = _NEAR_MISS_PREFIX.format(
                question=near_miss.document,
                answer=near_miss.metadata.get("answer", ""),
                query=query_text,
            )
        else:
            prompt = query_text

        try:
            client = self._get_client()
            response = client.models.generate_content(
                model=settings.gemini_model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=_SYSTEM_INSTRUCTION,
                    temperature=0.2,
                    max_output_tokens=200,
                ),
            )
            elapsed_ms = (time.perf_counter() - start) * 1000
            usage = getattr(response, "usage_metadata", None)
            return LLMAnswer(
                answer=response.text,
                used_near_miss_context=near_miss is not None,
                near_miss_id=near_miss.id if near_miss else None,
                error=None,
                latency_ms=elapsed_ms,
                prompt_tokens=getattr(usage, "prompt_token_count", None),
                completion_tokens=getattr(usage, "candidates_token_count", None),
            )
        except Exception as e:
            # Broad on purpose: covers google.genai's own ClientError /
            # ServerError plus httpx-level timeouts/connection errors, which
            # are not APIError subclasses. The error is reported, not
            # swallowed, so the route/logs can tell what actually happened.
            elapsed_ms = (time.perf_counter() - start) * 1000
            return LLMAnswer(
                answer=None,
                used_near_miss_context=near_miss is not None,
                near_miss_id=near_miss.id if near_miss else None,
                error=f"{type(e).__name__}: {e}",
                latency_ms=elapsed_ms,
            )


# Module-level singleton, imported wherever LLM generation is needed.
llm_service = LLMService()
