from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_db
from app.core.errors import AppError
from app.dependencies import get_project_for_user
from app.domain.director import CreativeVision, HumanDirectorOverride, ProjectContinuityReport
from app.models.orm import ProjectORM
from app.schemas.requests import (
    CreativeVisionUpsertRequest,
    HumanDirectorOverrideRequest,
    ProjectContinuityReviewRequest,
)
from app.services.director_service import director_service

router = APIRouter(prefix="/v1/projects/{project_id}/director", tags=["director"])


@router.post("/vision", response_model=CreativeVision)
async def establish_creative_vision(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> CreativeVision:
    """Establish AI Director creative vision from screenplay + preferences."""
    return await director_service.establish_vision(session, project)


@router.get("/vision", response_model=CreativeVision)
async def get_creative_vision(
    project: ProjectORM = Depends(get_project_for_user),
) -> CreativeVision:
    vision = await director_service.get_vision(project)
    if not vision:
        raise AppError(
            code="DIRECTOR_VISION_NOT_FOUND",
            message="No creative vision yet. POST /director/vision first.",
            status_code=404,
        )
    return vision


@router.put("/vision", response_model=CreativeVision)
async def upsert_creative_vision(
    data: CreativeVisionUpsertRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> CreativeVision:
    """Creator override of creative vision fields (locks, strictness, language)."""
    return await director_service.upsert_vision(
        session, project, data.model_dump(exclude_unset=True)
    )


@router.post("/continuity")
async def review_project_continuity(
    data: ProjectContinuityReviewRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """
    Project-wide consistency review across scenes (not single-clip only).

    Escalates ambiguous continuity calls to the human layer for recalibration.
    Uses OPENAI_REASONING_MODEL (gpt-5.5 by default).
    """
    report, revision_jobs = await director_service.review_project_continuity(
        session,
        project,
        assets_index=data.assets_index,
        create_revision_jobs=data.create_revision_jobs,
    )
    return {
        "report": report.model_dump(mode="json"),
        "revision_jobs": revision_jobs,
        "model": settings.openai_reasoning_model,
        "policy": {
            "director_min_score": settings.director_min_score,
            "max_scene_revisions": settings.max_scene_revisions,
        },
    }


@router.get("/continuity", response_model=ProjectContinuityReport)
async def get_project_continuity(
    project: ProjectORM = Depends(get_project_for_user),
) -> ProjectContinuityReport:
    report = await director_service.get_continuity_report(project)
    if not report:
        raise AppError(
            code="CONTINUITY_REPORT_NOT_FOUND",
            message="No continuity report yet. POST /director/continuity first.",
            status_code=404,
        )
    return report


@router.post("/human-override")
async def human_director_override(
    data: HumanDirectorOverrideRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """
    Human layer: approve/reject/lock scenes or continuity, apply corrections,
    and lock creative rules the Director must not regenerate away.
    """
    override = HumanDirectorOverride.model_validate(data.model_dump())
    return await director_service.apply_human_override(session, project, override)
