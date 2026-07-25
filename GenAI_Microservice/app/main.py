from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.models import HealthResponse, utc_now_iso
from app.routers import generation, scenes

app = FastAPI(
    title=settings.app_name,
    description="OrpheusAI GenAI Microservice — PocketFM Hackathon",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(generation.router)
app.include_router(scenes.router)


@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="healthy",
        service="genai",
        timestamp=utc_now_iso(),
    )


@app.get("/")
async def root():
    return {
        "message": "OrpheusAI GenAI Microservice",
        "docs": "/docs",
        "health": "/health",
    }
