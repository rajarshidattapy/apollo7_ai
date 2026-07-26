from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from app.config import settings
from app.services.gemini_media import GeminiMediaClient
from app.services.scene_pipeline import (
    build_planning_prompt,
    compile_scene,
    compile_sequence,
)
from app.video_models import (
    CompiledScene,
    CompiledSequence,
    CompileSceneRequest,
    CompileSequenceRequest,
    PlanningPromptRequest,
    PlanningPromptResponse,
    SceneSpec,
)

router = APIRouter(prefix="/api/video/scenes", tags=["video scenes"])


@router.post("/planning-prompt", response_model=PlanningPromptResponse)
async def planning_prompt(request: PlanningPromptRequest) -> PlanningPromptResponse:
    """Build an LLM prompt/schema that expands a screenplay scene into shots."""

    return build_planning_prompt(request)


@router.post("/plan", response_model=SceneSpec)
async def plan_scene(request: PlanningPromptRequest) -> SceneSpec:
    """Call Gemini with structured output to produce a production SceneSpec."""

    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured")
    try:
        client = GeminiMediaClient(settings.gemini_api_key)
        return await run_in_threadpool(
            client.plan_scene,
            request,
            model=settings.gemini_planner_model,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Gemini scene planning failed: {type(exc).__name__}: {exc}",
        ) from exc


@router.post("/compile", response_model=CompiledScene)
async def compile_scene_package(request: CompileSceneRequest) -> CompiledScene:
    """Validate continuity and compile keyframe/video prompts and provider payloads."""

    try:
        return compile_scene(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/compile-sequence", response_model=CompiledSequence)
async def compile_scene_sequence(
    request: CompileSequenceRequest,
) -> CompiledSequence:
    """Compile scenes together and validate continuity across scene boundaries."""

    try:
        return compile_sequence(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
