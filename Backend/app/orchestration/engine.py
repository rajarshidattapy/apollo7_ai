from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.logging import get_logger, log_extra
from app.domain.enums import ProjectStatus, WorkflowRunStatus
from app.models.orm import ProjectORM, WorkflowEventORM, WorkflowRunORM
from app.orchestration.transitions import validate_project_transition

logger = get_logger(__name__)

STAGE_BY_STATUS: dict[ProjectStatus, str] = {
    ProjectStatus.INGESTING_SOURCE: "source_ingestion",
    ProjectStatus.ANALYZING_STORY: "story_architecture",
    ProjectStatus.SCREENPLAY_READY: "script_generation",
    ProjectStatus.AWAITING_SCRIPT_APPROVAL: "script_approval",
    ProjectStatus.PLANNING_PRODUCTION: "scene_planning",
    ProjectStatus.GENERATING_MEDIA: "media_generation",
    ProjectStatus.REVIEWING_MEDIA: "director_review",
    ProjectStatus.REVISION_REQUIRED: "revision",
    ProjectStatus.FINAL_REVIEW: "final_review",
    ProjectStatus.COMPLETED: "completed",
}


class OrchestrationEngine:
    async def start_workflow(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> WorkflowRunORM:
        if project.status not in {ProjectStatus.DRAFT, ProjectStatus.FAILED}:
            raise AppError(
                code="INVALID_PROJECT_STATE",
                message="Workflow can only start from DRAFT or FAILED.",
                status_code=409,
                details={"current_state": project.status},
            )

        run = WorkflowRunORM(
            project_id=project.id,
            status=WorkflowRunStatus.RUNNING,
            current_stage="source_ingestion",
        )
        session.add(run)
        await session.flush()

        await self.transition_project(
            session,
            project,
            ProjectStatus.INGESTING_SOURCE,
            run.id,
            event_type="workflow_started",
        )
        project.current_workflow_run_id = run.id
        return run

    async def transition_project(
        self,
        session: AsyncSession,
        project: ProjectORM,
        target: ProjectStatus,
        workflow_run_id: UUID | None = None,
        event_type: str = "state_transition",
        payload: dict | None = None,
    ) -> None:
        current = ProjectStatus(project.status)
        validate_project_transition(current, target)

        event = WorkflowEventORM(
            workflow_run_id=workflow_run_id or project.current_workflow_run_id,
            project_id=project.id,
            event_type=event_type,
            from_state=current,
            to_state=target,
            payload=payload or {},
        )
        session.add(event)
        project.status = target

        logger.info(
            "Project state transition %s -> %s",
            current,
            target,
            extra=log_extra(project_id=str(project.id), workflow_run_id=str(workflow_run_id)),
        )

    async def cancel_workflow(
        self,
        session: AsyncSession,
        project: ProjectORM,
        run: WorkflowRunORM,
    ) -> None:
        validate_project_transition(ProjectStatus(project.status), ProjectStatus.CANCELLED)
        run.status = WorkflowRunStatus.CANCELLED
        project.status = ProjectStatus.CANCELLED
        session.add(
            WorkflowEventORM(
                workflow_run_id=run.id,
                project_id=project.id,
                event_type="workflow_cancelled",
                from_state=project.status,
                to_state=ProjectStatus.CANCELLED,
            )
        )


orchestration_engine = OrchestrationEngine()
