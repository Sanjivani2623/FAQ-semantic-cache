"""Analytics endpoint (Day 2, Task 7c).

GET /api/v1/analytics/summary - request/performance metrics computed from
the SQLite request log (see app/database/request_log.py for the exact
definitions of hit rate, LLM calls avoided, and P95).

Read-only, no query parameters: it always reports the "chat" origin, so
Day 3's evaluation/benchmark runs (tagged with a different origin) can never
skew the dashboard's numbers. Cache-content counts live in /cache/stats;
this endpoint is about traffic.

Note for clients: request rows are written by a background task AFTER the
chat response is sent, so a summary fetched in the same instant as a chat
response may not include that request yet.
"""
import logging
import sqlite3

from fastapi import APIRouter, HTTPException

from app.database import request_log
from app.schemas.analytics import AnalyticsSummaryResponse

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/analytics/summary", response_model=AnalyticsSummaryResponse)
def analytics_summary() -> AnalyticsSummaryResponse:
    try:
        return AnalyticsSummaryResponse(**request_log.summary(origin="chat"))
    except (sqlite3.Error, OSError):
        # Unlike log_request() (which swallows failures so /chat never
        # breaks), a failed READ should tell the dashboard honestly that the
        # data is unavailable, not return empty/zero metrics.
        logger.exception("Failed to read request log for analytics summary")
        raise HTTPException(status_code=503, detail="Request log is unavailable.")
