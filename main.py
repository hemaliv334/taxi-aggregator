"""
Application entry point.

Initialises the FastAPI app, mounts CORS middleware for the frontend,
and includes the API router.

Run with:
    uvicorn main:app --reload
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.endpoints import router as fare_router

# ── Logging ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)

# ── FastAPI application ─────────────────────────────────────────────────
app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description=(
        "AI-powered ride fare aggregation engine. "
        "Compares estimated fares across Uber, Ola, and Rapido "
        "for any Indian city route."
    ),
)

# ── CORS – allow the frontend to connect ────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",   # Local dev (React / Next.js default)
        "http://localhost:5173",   # Local dev (Vite default)
        "http://localhost:5500",   # Live Server (VS Code)
        "http://127.0.0.1:5500",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ─────────────────────────────────────────────────────────────
app.include_router(fare_router)


@app.get("/", tags=["Health"])
async def health_check():
    """Lightweight liveness probe."""
    return {"status": "ok", "app": settings.APP_NAME}
