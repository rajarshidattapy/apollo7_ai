from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.domain.enums import OutputFormat, ProjectStatus
from app.domain.project import CreativePreferences
from app.models.orm import ProjectORM, WorkflowRunORM
from app.orchestration.engine import orchestration_engine
from app.schemas.common import (
    ProjectCreateRequest,
    ProjectResponse,
    ProjectUpdateRequest,
)


def _to_response(project: ProjectORM) -> ProjectResponse:
    prefs = project.creative_preferences or {}
    return ProjectResponse(
        id=project.id,
        owner_id=project.owner_id,
        title=project.title,
        status=ProjectStatus(project.status),
        source_language=project.source_language,
        target_languages=project.target_languages or [],
        genre=project.genre,
        target_audience=project.target_audience,
        target_duration_seconds=project.target_duration_seconds,
        output_formats=[OutputFormat(f) for f in (project.output_formats or [])],
        creative_preferences=CreativePreferences(**prefs),
        current_workflow_run_id=project.current_workflow_run_id,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


class ProjectService:
    async def create(
        self,
        session: AsyncSession,
        owner_id: str,
        data: ProjectCreateRequest,
    ) -> ProjectResponse:
        project = ProjectORM(
            owner_id=owner_id,
            title=data.title,
            source_language=data.source_language,
            target_languages=data.target_languages,
            genre=data.genre,
            target_audience=data.target_audience,
            target_duration_seconds=data.target_duration_seconds,
            output_formats=[f.value for f in data.output_formats],
            creative_preferences=data.creative_preferences.model_dump(),
            status=ProjectStatus.DRAFT,
        )
        session.add(project)
        await session.flush()
        return _to_response(project)

    async def get(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: str,
    ) -> ProjectResponse:
        project = await self._get_owned(session, project_id, owner_id)
        return _to_response(project)

    async def update(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: str,
        data: ProjectUpdateRequest,
    ) -> ProjectResponse:
        project = await self._get_owned(session, project_id, owner_id)
        if data.title is not None:
            project.title = data.title
        if data.genre is not None:
            project.genre = data.genre
        if data.target_audience is not None:
            project.target_audience = data.target_audience
        if data.target_duration_seconds is not None:
            project.target_duration_seconds = data.target_duration_seconds
        if data.target_languages is not None:
            project.target_languages = data.target_languages
        if data.output_formats is not None:
            project.output_formats = [f.value for f in data.output_formats]
        if data.creative_preferences is not None:
            project.creative_preferences = data.creative_preferences.model_dump()
        await session.flush()
        # ``updated_at`` is maintained by Postgres.  Refresh it explicitly so
        # response serialization never triggers implicit async I/O.
        await session.refresh(project)
        return _to_response(project)

    async def start_run(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: str,
    ) -> WorkflowRunORM:
        project = await self._get_owned(session, project_id, owner_id)
        return await orchestration_engine.start_workflow(session, project)

    async def cancel(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: str,
    ) -> ProjectResponse:
        project = await self._get_owned(session, project_id, owner_id)
        if not project.current_workflow_run_id:
            raise AppError(
                code="NO_ACTIVE_WORKFLOW",
                message="No active workflow to cancel.",
                status_code=409,
            )
        run = await session.get(WorkflowRunORM, project.current_workflow_run_id)
        if not run:
            raise AppError(
                code="WORKFLOW_NOT_FOUND",
                message="Workflow run not found.",
                status_code=404,
            )
        await orchestration_engine.cancel_workflow(session, project, run)
        await session.flush()
        return _to_response(project)

    async def _get_owned(
        self,
        session: AsyncSession,
        project_id: UUID,
        owner_id: str,
    ) -> ProjectORM:
        result = await session.execute(
            select(ProjectORM).where(
                ProjectORM.id == project_id,
                ProjectORM.owner_id == owner_id,
                ProjectORM.deleted_at.is_(None),
            )
        )
        project = result.scalar_one_or_none()
        if not project:
            raise AppError(
                code="PROJECT_NOT_FOUND", message="Project not found.", status_code=404
            )
        return project


project_service = ProjectService()
