from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.dependencies import get_project_for_user
from app.domain.enums import ProjectStatus, SceneStatus
from app.models.orm import ProjectORM, SceneORM
from app.orchestration.engine import orchestration_engine
from app.schemas.requests import SceneGenerateRequest, SceneRegenerateRequest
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
        raise AppError(code="SCENE_NOT_FOUND", message="Scene not found.", status_code=404)

    if project.status != ProjectStatus.PLANNING_PRODUCTION:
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
        "jobs": [{"id": str(j.id), "job_type": j.job_type, "status": j.status} for j in jobs],
    }


@router.post("/{scene_id}/review")
async def review_scene(
    scene_id: UUID,
    project: ProjectORM = Depends(get_project_for_user),
) -> dict:
    raise AppError(
        code="NOT_IMPLEMENTED",
        message="Director review pipeline not yet implemented.",
        status_code=501,
        details={"scene_id": str(scene_id)},
    )


@router.post("/{scene_id}/approve")
async def approve_scene(
    scene_id: UUID,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    scene = await session.get(SceneORM, scene_id)
    if not scene or scene.project_id != project.id:
        raise AppError(code="SCENE_NOT_FOUND", message="Scene not found.", status_code=404)
    scene.status = SceneStatus.APPROVED
    await session.flush()
    return {"scene_id": str(scene_id), "status": scene.status}


@router.post("/{scene_id}/regenerate", status_code=202)
async def regenerate_scene(
    scene_id: UUID,
    data: SceneRegenerateRequest,
    project: ProjectORM = Depends(get_project_for_user),
) -> dict:
    raise AppError(
        code="NOT_IMPLEMENTED",
        message="Revision Router regeneration not yet implemented.",
        status_code=501,
        details={"scene_id": str(scene_id), "preserve": data.preserve},
    )
