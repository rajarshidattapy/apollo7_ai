from fastapi import APIRouter, HTTPException

from app.models import GenerateRequest, GenerateResponse
from app.services.story_generator import generate_story

router = APIRouter(prefix="/api", tags=["generation"])


@router.post("/generate", response_model=GenerateResponse)
async def generate(request: GenerateRequest) -> GenerateResponse:
    try:
        return await generate_story(request.prompt)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Generation failed: {exc}",
        ) from exc
