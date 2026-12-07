"""Health check endpoint - confirms the API process is up and the
embedding model / FAQ index were loaded at startup (Task 1 just wires
the route; startup loading is verified in main.py).
"""
from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health_check() -> dict:
    return {"status": "ok"}
