from fastapi import APIRouter, HTTPException

from app.models import (
    Story,
    StoryGenerateRequest,
    StoryGenerateResponse,
    StoryListResponse,
    new_story_id,
    utc_now_iso,
)
from app.services.genai_client import generate_story_via_genai

router = APIRouter(prefix="/api/stories", tags=["stories"])

# In-memory store for hackathon scaffold — replace with DB in production
_stories: list[Story] = []


@router.get("", response_model=StoryListResponse)
async def list_stories() -> StoryListResponse:
    return StoryListResponse(stories=_stories)


@router.post("/generate", response_model=StoryGenerateResponse)
async def generate_story(request: StoryGenerateRequest) -> StoryGenerateResponse:
    try:
        result = await generate_story_via_genai(request.prompt)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"GenAI service error: {exc}",
        ) from exc

    story = Story(
        id=result.id or new_story_id(),
        title=f"Story: {request.prompt[:50]}{'...' if len(request.prompt) > 50 else ''}",
        prompt=request.prompt,
        content=result.story,
        created_at=utc_now_iso(),
    )
    _stories.insert(0, story)

    return StoryGenerateResponse(story=result.story, id=story.id)
