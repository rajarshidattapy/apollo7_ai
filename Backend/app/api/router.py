from fastapi import APIRouter

from app.api.v1 import (
    characters,
    cinematic,
    projects,
    reviews,
    scenes,
    scripts,
    sources,
    webhooks,
)

api_router = APIRouter()
api_router.include_router(cinematic.router)
api_router.include_router(projects.router)
api_router.include_router(sources.router)
api_router.include_router(scripts.router)
api_router.include_router(characters.router)
api_router.include_router(scenes.router)
api_router.include_router(reviews.router)
api_router.include_router(webhooks.router)
