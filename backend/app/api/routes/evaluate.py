"""POST /api/v1/evaluate (Day 3 Task 2).

Runs the full benchmark (FAQ-only retrieval, no Gemini calls - see
evaluation/benchmark.py) and persists it to the new eval_run / eval_result
SQLite tables (app/database/eval_log.py) - NEVER to request_log (the Day 3
decision log reserves that table for the 'chat' origin, and, if a live-LLM
benchmark is ever added, origin='benchmark').

A persistence failure does not throw away a result the caller already paid
the (multi-second, 100-query x repetitions) cost to compute: run_id is None
in that case, the failure is logged server-side, and the live results are
still returned in full - the same "an infra failure must not spoil a good
result" philosophy as chat.py's request logging and cache write-back.
"""
import logging
from dataclasses import asdict

from fastapi import APIRouter

from app.database.eval_log import save_benchmark_result
from app.schemas.evaluate import (
    EvaluateRequest,
    EvaluateResponse,
    LatencyStatsSchema,
    RunConditionsSchema,
    ThresholdResultSchema,
)
from evaluation.benchmark import run_benchmark

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/evaluate", response_model=EvaluateResponse)
def evaluate(request: EvaluateRequest) -> EvaluateResponse:
    result = run_benchmark(
        thresholds=request.thresholds, repetitions=request.repetitions
    )

    run_id: int | None
    try:
        run_id = save_benchmark_result(result)
    except Exception:
        logger.exception("Failed to persist evaluation run")
        run_id = None

    return EvaluateResponse(
        run_id=run_id,
        run_conditions=RunConditionsSchema(**asdict(result.run_conditions)),
        latency=LatencyStatsSchema(**asdict(result.latency)),
        thresholds=[
            ThresholdResultSchema(**asdict(tr)) for tr in result.thresholds.values()
        ],
    )
