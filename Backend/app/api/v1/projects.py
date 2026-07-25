from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user_id
from app.schemas.common import (
    AcceptedResponse,
    HealthResponse,
    ProjectCreateRequest,
    ProjectResponse,
    ProjectStatusResponse,
    ProjectUpdateRequest,
)
from app.services.project_service import project_service

router = APIRouter(prefix="/v1/projects", tags=["projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    data: ProjectCreateRequest,
    owner_id=Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    return await project_service.create(session, owner_id, data)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: str,
    owner_id=Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    from uuid import UUID

    return await project_service.get(session, UUID(project_id), owner_id)


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: str,
    data: ProjectUpdateRequest,
    owner_id=Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    from uuid import UUID

    return await project_service.update(session, UUID(project_id), owner_id, data)


@router.post("/{project_id}/run", response_model=AcceptedResponse, status_code=202)
async def run_project(
    project_id: str,
    owner_id=Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> AcceptedResponse:
    from uuid import UUID

    from app.workers.story_tasks import enqueue_story_pipeline

    run = await project_service.start_run(session, UUID(project_id), owner_id)
    await session.commit()
    await enqueue_story_pipeline(str(run.project_id), str(run.id))
    return AcceptedResponse(
        message="Workflow started.",
        workflow_run_id=run.id,
    )


@router.post("/{project_id}/cancel", response_model=ProjectResponse)
async def cancel_project(
    project_id: str,
    owner_id=Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    from uuid import UUID

    return await project_service.cancel(session, UUID(project_id), owner_id)


@router.get("/{project_id}/status", response_model=ProjectStatusResponse)
async def project_status(
    project_id: str,
    owner_id=Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> ProjectStatusResponse:
    from uuid import UUID

    from app.domain.enums import ProjectStatus, WorkflowRunStatus
    from app.models.orm import WorkflowRunORM

    project = await project_service.get(session, UUID(project_id), owner_id)
    workflow_status = None
    current_stage = None
    if project.current_workflow_run_id:
        run = await session.get(WorkflowRunORM, project.current_workflow_run_id)
        if run:
            workflow_status = WorkflowRunStatus(run.status)
            current_stage = run.current_stage

    return ProjectStatusResponse(
        project_id=project.id,
        status=ProjectStatus(project.status),
        current_workflow_run_id=project.current_workflow_run_id,
        current_stage=current_stage,
        workflow_status=workflow_status,
    )
