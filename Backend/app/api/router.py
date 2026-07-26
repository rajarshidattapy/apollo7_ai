from fastapi import APIRouter

from app.api.v1 import (
    auth,
    character_jobs,
    characters,
    media_assets,
    projects,
    reviews,
    scenes,
    scripts,
    sources,
    video_jobs,
    webhooks,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(character_jobs.router)
api_router.include_router(video_jobs.router)
api_router.include_router(projects.router)
api_router.include_router(media_assets.router)
api_router.include_router(sources.router)
api_router.include_router(scripts.router)
api_router.include_router(characters.router)
api_router.include_router(scenes.router)
api_router.include_router(reviews.router)
api_router.include_router(webhooks.router)
