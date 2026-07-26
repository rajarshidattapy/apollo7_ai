from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_db
from app.core.errors import AppError
from app.dependencies import get_project_for_user
from app.domain.enums import ProjectStatus, SceneStatus
from app.models.orm import ProjectORM, SceneORM
from app.orchestration.engine import orchestration_engine
from app.schemas.requests import (
    SceneGenerateRequest,
    SceneRecalibrateRequest,
    SceneRegenerateRequest,
    SceneReviewRequest,
)
from app.services.director_service import director_service
from app.services.generation_service import generation_service
from app.services.screenplay_service import scene_service

router = APIRouter(prefix="/v1/projects/{project_id}/scenes", tags=["scenes"])


@router.post("/plan", status_code=202)
async def plan_scenes(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await scene_service.plan_scenes(session, project)


@router.get("")
async def list_scenes(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    return await scene_service.list_scenes(session, project.id)


@router.get("/{scene_id}")
async def get_scene(
    scene_id: UUID,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    return await scene_service.get_scene(session, project.id, scene_id)


@router.post("/{scene_id}/generate", status_code=202)
async def generate_scene(
    scene_id: UUID,
    data: SceneGenerateRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    scene = await session.get(SceneORM, scene_id)
    if not scene or scene.project_id != project.id:
        raise AppError(
            code="SCENE_NOT_FOUND", message="Scene not found.", status_code=404
        )

    if project.status == ProjectStatus.PLANNING_PRODUCTION:
        await orchestration_engine.transition_project(
            session,
            project,
            ProjectStatus.GENERATING_MEDIA,
            project.current_workflow_run_id,
            event_type="media_generation_started",
        )

    scene.status = SceneStatus.GENERATING
    jobs = await generation_service.create_scene_jobs(
        session, project.id, scene, data.job_types
    )
    return {
        "scene_id": str(scene_id),
        "jobs": [
            {"id": str(j.id), "job_type": j.job_type, "status": j.status} for j in jobs
        ],
    }


@router.post("/{scene_id}/review")
async def review_scene(
    scene_id: UUID,
    data: SceneReviewRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """AI Director multimodal quality review for a generated scene."""
    review, revision_jobs = await director_service.review_scene(
        session,
        project,
        scene_id,
        generation_version=data.generation_version,
        asset_urls=data.asset_urls,
        transcript=data.transcript,
        technical_metrics=data.technical_metrics,
        notes=data.notes,
        create_revision_jobs=data.create_revision_jobs,
    )
    return {
        "review": review.model_dump(mode="json"),
        "revision_jobs": revision_jobs,
        "policy": {
            "director_min_score": settings.director_min_score,
            "max_scene_revisions": settings.max_scene_revisions,
        },
    }


@router.post("/{scene_id}/recalibrate")
async def recalibrate_scene(
    scene_id: UUID,
    data: SceneRecalibrateRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Compare previous review vs revised generation and decide next action."""
    result, revision_jobs = await director_service.recalibrate_scene(
        session,
        project,
        scene_id,
        previous_review_id=data.previous_review_id,
        generation_version=data.generation_version,
        asset_urls=data.asset_urls,
        transcript=data.transcript,
        technical_metrics=data.technical_metrics,
        create_revision_jobs=data.create_revision_jobs,
    )
    return {
        "recalibration": result.model_dump(mode="json"),
        "revision_jobs": revision_jobs,
    }


@router.post("/{scene_id}/approve")
async def approve_scene(
    scene_id: UUID,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    scene = await session.get(SceneORM, scene_id)
    if not scene or scene.project_id != project.id:
        raise AppError(
            code="SCENE_NOT_FOUND", message="Scene not found.", status_code=404
        )
    scene.status = SceneStatus.APPROVED
    await session.flush()
    return {"scene_id": str(scene_id), "status": scene.status}


@router.post("/{scene_id}/regenerate", status_code=202)
async def regenerate_scene(
    scene_id: UUID,
    data: SceneRegenerateRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    """Route director corrections into targeted generation jobs."""
    return await director_service.regenerate_from_review(
        session,
        project,
        scene_id,
        job_types=data.job_types or None,
        preserve=data.preserve,
        correction_instruction=data.correction_instruction,
        review_id=data.review_id,
    )
