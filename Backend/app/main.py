from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.models import HealthResponse, utc_now_iso
from app.routers import stories

app = FastAPI(
    title=settings.app_name,
    description="OrpheusAI Backend API — PocketFM Hackathon",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stories.router)


@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="healthy",
        service="backend",
        timestamp=utc_now_iso(),
    )


@app.get("/")
async def root():
    return {
        "message": "OrpheusAI Backend API",
        "docs": "/docs",
        "health": "/health",
    }
