"""Schemas for POST /api/v1/evaluate (Day 3 Task 2).

Request body: thresholds (default the five from PROJECT_PLAN.md) and
repetitions (default 3; the warm-up pass is separate and always discarded,
see evaluation/benchmark.py). Response mirrors
evaluation.benchmark.BenchmarkResult field-for-field - built via
dataclasses.asdict() in the route (app/api/routes/evaluate.py), so this
file and that one cannot silently drift apart on field names.
"""
from pydantic import BaseModel, Field, field_validator

from evaluation.benchmark import DEFAULT_REPETITIONS, DEFAULT_THRESHOLDS


class EvaluateRequest(BaseModel):
    thresholds: list[float] = Field(default_factory=lambda: list(DEFAULT_THRESHOLDS))
    repetitions: int = DEFAULT_REPETITIONS

    @field_validator("thresholds")
    @classmethod
    def _non_empty_and_in_range(cls, v: list[float]) -> list[float]:
        if not v:
            raise ValueError("thresholds must not be empty")
        for t in v:
            if not (0.0 < t <= 1.0):
                raise ValueError(f"threshold {t} must be in (0, 1]")
        return v

    @field_validator("repetitions")
    @classmethod
    def _at_least_one(cls, v: int) -> int:
        if v < 1:
            raise ValueError("repetitions must be >= 1")
        return v


class EvalExampleSchema(BaseModel):
    query_id: str
    query_text: str
    expected_faq_id: str | None
    category: str
    language: str
    matched_id: str | None
    similarity: float | None
    reason: str


class ThresholdResultSchema(BaseModel):
    threshold: float
    true_positives: int
    false_positives: int
    false_negatives: int
    true_negatives: int
    wrong_match_hits: int
    precision: float | None
    recall: float | None
    hit_rate: float
    false_positive_examples: list[EvalExampleSchema]
    false_negative_examples: list[EvalExampleSchema]


class LatencyStatsSchema(BaseModel):
    avg_embed_ms: float
    p95_embed_ms: float
    avg_query_ms: float
    p95_query_ms: float
    avg_total_ms: float
    p95_total_ms: float
    samples: int


class RunConditionsSchema(BaseModel):
    embedding_model: str
    dataset_size: int
    total_positives: int
    total_negatives: int
    thresholds: list[float]
    repetitions: int
    top_k: int
    platform: str
    processor: str
    cpu_count: int | None


class EvaluateResponse(BaseModel):
    run_id: int | None
    """None if the run completed but could not be persisted - see the
    route's docstring. The computed results are still returned either way."""
    run_conditions: RunConditionsSchema
    latency: LatencyStatsSchema
    thresholds: list[ThresholdResultSchema]
