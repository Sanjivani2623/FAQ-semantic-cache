"""POST /api/v1/chat.

Hit path (Task 2): wired to cache_service.lookup(). Returns the cached
answer, similarity score, and matched entry ID.

Miss path (Task 3, this file): calls llm_service.generate_answer(), which
handles the near-miss context-assisted fallback internally using the
decision's candidate list. A provider error/timeout still returns HTTP 200
with a safe fallback message - per the project plan, "handle provider
errors and timeouts" means the user gets a graceful response, not a 500.

Task 5 (this change): after a successful Gemini answer, cache_eligibility
decides whether it may be stored; eligible answers are written back via
cache_service.insert(). Ineligible ones are simply not stored, and the
response reports why (`not_stored_reason`). Storing is skipped entirely when
settings.cache_store_generated is False (needed for Day 3's evaluation runs).
"""
import logging
import time

from fastapi import APIRouter

from app.core.config import settings
from app.schemas.chat import ChatRequest, ChatResponse
from app.services import cache_service
from app.services.cache_eligibility import check_eligibility, detect_language
from app.services.llm_service import llm_service

logger = logging.getLogger(__name__)
router = APIRouter()

_LLM_ERROR_FALLBACK = (
    "Sorry, I'm having trouble answering that right now. Please try again "
    "in a moment."
)


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    result = cache_service.lookup(request.query)
    decision = result.decision

    if decision.is_hit and decision.match is not None:
        match = decision.match
        return ChatResponse(
            query=request.query,
            cache_hit=True,
            answer=match.metadata.get("answer"),
            similarity=match.similarity,
            matched_id=match.id,
            category=match.metadata.get("category"),
            lookup_latency_ms=result.lookup_latency_ms,
            total_latency_ms=result.lookup_latency_ms,
        )

    # Cache miss: call Gemini, with near-miss context if llm_service finds
    # a close-but-not-quite candidate in decision.candidates.
    llm_result = llm_service.generate_answer(
        request.query, decision.candidates, decision.threshold
    )
    answer = llm_result.answer if llm_result.answer is not None else _LLM_ERROR_FALLBACK

    # Task 5: write the generated answer back only if it is eligible.
    store_start = time.perf_counter()
    stored_entry_id: str | None = None
    not_stored_reason: str | None = None
    if not settings.cache_store_generated:
        not_stored_reason = "store_disabled"
    else:
        eligibility = check_eligibility(
            request.query,
            llm_result.answer,  # raw Gemini answer, not the error fallback text
            used_near_miss_context=llm_result.used_near_miss_context,
            error=llm_result.error,
        )
        if eligibility.eligible:
            question = request.query.strip()
            try:
                stored_entry_id = cache_service.insert(
                    question=question,
                    answer=llm_result.answer.strip(),
                    category="generated",
                    language=detect_language(question),
                )
            except Exception:
                # A storage failure must never turn a good answer into a 500.
                logger.exception("Failed to store generated answer in cache")
                not_stored_reason = "insert_failed"
        else:
            not_stored_reason = eligibility.reason
    store_ms = (time.perf_counter() - store_start) * 1000

    # Total includes the write-back time, since the user waits for it too.
    total_latency_ms = result.lookup_latency_ms + llm_result.latency_ms + store_ms

    return ChatResponse(
        query=request.query,
        cache_hit=False,
        answer=answer,
        used_near_miss_context=llm_result.used_near_miss_context,
        near_miss_id=llm_result.near_miss_id,
        error=llm_result.error,
        stored_entry_id=stored_entry_id,
        not_stored_reason=not_stored_reason,
        lookup_latency_ms=result.lookup_latency_ms,
        llm_latency_ms=llm_result.latency_ms,
        total_latency_ms=total_latency_ms,
    )
