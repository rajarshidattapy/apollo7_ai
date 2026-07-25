from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies import get_project_for_user
from app.domain.screenplay import Screenplay
from app.models.orm import ProjectORM
from app.schemas.requests import ScreenplayParametersUpdateRequest, ScreenplayTweakRequest
from app.schemas.screenplay import (
    TAG_VOCABULARY,
    ScreenplayGenerateResponse,
    ScriptAnalysisResponse,
    TagVocabularyResponse,
)
from app.services.screenplay_service import screenplay_service

router = APIRouter(prefix="/v1/projects/{project_id}/screenplay", tags=["screenplay"])


@router.get("/tags", response_model=TagVocabularyResponse)
async def get_performance_tags() -> TagVocabularyResponse:
    """Return all available performance tag vocabularies for the UI."""
    return TAG_VOCABULARY


@router.post("/analyze", response_model=ScriptAnalysisResponse, status_code=status.HTTP_201_CREATED)
async def analyze_script(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> ScriptAnalysisResponse:
    """
    Analyze the uploaded script with the Script Analyzer agent.

    Extracts genre, emotions, dopamine curve, climax intensity, and recommended
    performance tags (emotional states, reactions, cognitive beats, tone cues).
    """
    from app.domain.screenplay import ScreenplayParameters, ScriptAnalysis

    row = await screenplay_service.analyze(session, project)
    return ScriptAnalysisResponse(
        project_id=project.id,
        version=row.version,
        analysis=ScriptAnalysis.model_validate(row.analysis),
        parameters=ScreenplayParameters.model_validate(row.parameters),
    )


@router.get("/analysis", response_model=ScriptAnalysisResponse)
async def get_script_analysis(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> ScriptAnalysisResponse:
    from app.domain.screenplay import ScreenplayParameters, ScriptAnalysis

    row = await screenplay_service.get_analysis(session, project.id)
    return ScriptAnalysisResponse(
        project_id=project.id,
        version=row.version,
        analysis=ScriptAnalysis.model_validate(row.analysis),
        parameters=ScreenplayParameters.model_validate(row.parameters),
    )


@router.patch("/parameters", response_model=ScriptAnalysisResponse)
async def update_parameters(
    data: ScreenplayParametersUpdateRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> ScriptAnalysisResponse:
    """
    Tweak generation parameters before generate/tweak LLM calls.

    Adjust genre emphasis, emotional intensity, climax dopamine boost, pacing,
    and which performance tags the LLM may use.
    """
    from app.domain.screenplay import ScreenplayParameters, ScriptAnalysis

    row = await screenplay_service.update_parameters(session, project.id, data.parameters)
    return ScriptAnalysisResponse(
        project_id=project.id,
        version=row.version,
        analysis=ScriptAnalysis.model_validate(row.analysis),
        parameters=ScreenplayParameters.model_validate(row.parameters),
    )


@router.post("/generate", response_model=ScreenplayGenerateResponse, status_code=status.HTTP_201_CREATED)
async def generate_screenplay(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> ScreenplayGenerateResponse:
    """
    Generate a tagged production screenplay from the uploaded script.

    Uses OpenAI (when OPENAI_API_KEY is set) with the latest analysis and parameters.
    """
    row, warnings = await screenplay_service.generate(session, project)
    return ScreenplayGenerateResponse(
        screenplay=Screenplay.model_validate(row.payload),
        warnings=warnings,
    )


@router.get("")
async def get_screenplay(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    return await screenplay_service.get_latest(session, project.id)


@router.post("/approve")
async def approve_screenplay(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    return await screenplay_service.approve(session, project)


@router.post("/tweak", response_model=ScreenplayGenerateResponse)
async def tweak_screenplay(
    data: ScreenplayTweakRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> ScreenplayGenerateResponse:
    """
    Tweak the screenplay via natural language instruction and/or parameter overrides.

    Creates a new version. Example instructions:
    - "Make Scene 2 more suspenseful"
    - "Increase climax dopamine and add more [gasps] reactions"
    - "Make the protagonist speak more [playfully]"
    """
    row, warnings = await screenplay_service.tweak(
        session,
        project,
        instruction=data.instruction,
        parameters=data.parameters,
        preserve=data.preserve,
    )
    return ScreenplayGenerateResponse(
        screenplay=Screenplay.model_validate(row.payload),
        warnings=warnings,
    )
