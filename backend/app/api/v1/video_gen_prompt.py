from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.dependencies import get_project_for_user
from app.domain.video_gen_prompt import VideoGenPromptPackage
from app.models.orm import ProjectORM
from app.services.video_gen_prompt_service import video_gen_prompt_service

router = APIRouter(prefix="/v1/projects/{project_id}", tags=["video-gen-prompt"])


@router.post("/video-gen-prompt", response_model=VideoGenPromptPackage)
@router.post("/video-gen-promt", response_model=VideoGenPromptPackage, include_in_schema=False)
async def generate_video_gen_prompt(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> VideoGenPromptPackage:
    """
    Build the three-part JSON package for the video generation microservice:

    1. scene_prompts — short cinematic clips (≈4–6s) with multi-angle coverage + frames
    2. character_prompts — locked identity prompts for consistency
    3. screenplay — latest screenplay payload
    """
    return await video_gen_prompt_service.generate(session, project)


@router.get("/video-gen-prompt", response_model=VideoGenPromptPackage)
async def get_video_gen_prompt(
    project: ProjectORM = Depends(get_project_for_user),
) -> VideoGenPromptPackage:
    cached = await video_gen_prompt_service.get_cached(project)
    if not cached:
        raise AppError(
            code="VIDEO_GEN_PROMPT_NOT_FOUND",
            message="No video-gen prompt package yet. POST /video-gen-prompt first.",
            status_code=404,
        )
    return cached
