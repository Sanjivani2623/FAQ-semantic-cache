"""POST /api/v1/chat.

Hit path (Task 2): wired to cache_service.lookup(). Returns the cached
answer, similarity score, and matched entry ID.

Miss path (Task 3, this file): calls llm_service.generate_answer(), which
handles the near-miss context-assisted fallback internally using the
decision's candidate list. A provider error/timeout still returns HTTP 200
with a safe fallback message - per the project plan, "handle provider
errors and timeouts" means the user gets a graceful response, not a 500.

Still NOT done here (Task 5, next): storing the generated answer back into
the cache when it's eligible - today's miss path always calls Gemini fresh,
nothing is cached yet from this endpoint.
"""
from fastapi import APIRouter

from app.schemas.chat import ChatRequest, ChatResponse
from app.services import cache_service
from app.services.llm_service import llm_service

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
    total_latency_ms = result.lookup_latency_ms + llm_result.latency_ms

    return ChatResponse(
        query=request.query,
        cache_hit=False,
        answer=answer,
        used_near_miss_context=llm_result.used_near_miss_context,
        near_miss_id=llm_result.near_miss_id,
        error=llm_result.error,
        lookup_latency_ms=result.lookup_latency_ms,
        llm_latency_ms=llm_result.latency_ms,
        total_latency_ms=total_latency_ms,
    )
