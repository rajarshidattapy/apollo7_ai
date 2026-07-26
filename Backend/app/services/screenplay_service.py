from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext
from app.agents.scene_planner import scene_planner_agent
from app.agents.script_agent import screenplay_agent
from app.agents.script_analyzer import script_analyzer_agent
from app.core.errors import AppError
from app.domain.enums import ProjectStatus
from app.domain.screenplay import Screenplay, ScreenplayParameters, ScriptAnalysis
from app.models.orm import ProjectORM, SceneORM, ScreenplayVersionORM, ScriptAnalysisORM
from app.orchestration.engine import orchestration_engine
from app.services.source_service import source_service


class ScreenplayService:
    async def analyze(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> ScriptAnalysisORM:
        normalized_text = await source_service.get_normalized_story(session, project.id)

        if project.status == ProjectStatus.DRAFT:
            await orchestration_engine.transition_project(
                session,
                project,
                ProjectStatus.INGESTING_SOURCE,
                project.current_workflow_run_id,
                event_type="source_ingested",
            )

        await orchestration_engine.transition_project(
            session,
            project,
            ProjectStatus.ANALYZING_STORY,
            project.current_workflow_run_id,
            event_type="script_analysis_started",
        )

        ctx = AgentContext(
            project_id=project.id,
            workflow_run_id=project.current_workflow_run_id,
            inputs={
                "normalized_text": normalized_text,
                "title": project.title,
                "target_audience": project.target_audience or "general",
                "target_duration_seconds": project.target_duration_seconds or 180,
            },
        )
        result = await script_analyzer_agent.run(ctx)
        parameters = ScreenplayParameters.from_analysis(result.data)
        if project.genre:
            parameters.genre_emphasis = project.genre

        row = await script_analyzer_agent.persist(session, ctx, result, parameters)
        await session.flush()
        return row

    async def get_analysis(
        self,
        session: AsyncSession,
        project_id: UUID,
    ) -> ScriptAnalysisORM:
        result = await session.execute(
            select(ScriptAnalysisORM)
            .where(ScriptAnalysisORM.project_id == project_id)
            .order_by(ScriptAnalysisORM.version.desc())
            .limit(1)
        )
        row = result.scalar_one_or_none()
        if not row:
            raise AppError(
                code="ANALYSIS_NOT_FOUND",
                message="No script analysis found. Run POST /screenplay/analyze first.",
                status_code=404,
            )
        return row

    async def update_parameters(
        self,
        session: AsyncSession,
        project_id: UUID,
        parameters: ScreenplayParameters,
    ) -> ScriptAnalysisORM:
        row = await self.get_analysis(session, project_id)
        row.parameters = parameters.model_dump(mode="json")
        await session.flush()
        return row

    async def generate(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> tuple[ScreenplayVersionORM, list[str]]:
        normalized_text = await source_service.get_normalized_story(session, project.id)

        try:
            analysis_row = await self.get_analysis(session, project.id)
        except AppError:
            analysis_row = await self.analyze(session, project)

        analysis = ScriptAnalysis.model_validate(analysis_row.analysis)
        parameters = ScreenplayParameters.model_validate(analysis_row.parameters)

        latest_screenplay = await self._latest_screenplay_version(session, project.id)
        next_version = (latest_screenplay.version + 1) if latest_screenplay else 1

        current = ProjectStatus(project.status)
        # Re-generate from approval: step back into the generation path first.
        if current == ProjectStatus.AWAITING_SCRIPT_APPROVAL:
            await orchestration_engine.transition_project(
                session,
                project,
                ProjectStatus.ANALYZING_STORY,
                project.current_workflow_run_id,
                event_type="screenplay_regeneration_started",
            )
        elif current not in {
            ProjectStatus.ANALYZING_STORY,
            ProjectStatus.SCREENPLAY_READY,
        }:
            await orchestration_engine.transition_project(
                session,
                project,
                ProjectStatus.ANALYZING_STORY,
                project.current_workflow_run_id,
                event_type="screenplay_generation_started",
            )

        ctx = AgentContext(
            project_id=project.id,
            workflow_run_id=project.current_workflow_run_id,
            inputs={
                "mode": "generate",
                "normalized_text": normalized_text,
                "analysis": analysis.model_dump(mode="json"),
                "parameters": parameters.model_dump(mode="json"),
                "title": project.title,
                "version": next_version,
            },
        )
        result = await screenplay_agent.run(ctx)
        screenplay_row = await screenplay_agent.persist(session, project.id, result)

        if ProjectStatus(project.status) != ProjectStatus.SCREENPLAY_READY:
            await orchestration_engine.transition_project(
                session,
                project,
                ProjectStatus.SCREENPLAY_READY,
                project.current_workflow_run_id,
                event_type="screenplay_generated",
            )
        if ProjectStatus(project.status) != ProjectStatus.AWAITING_SCRIPT_APPROVAL:
            await orchestration_engine.transition_project(
                session,
                project,
                ProjectStatus.AWAITING_SCRIPT_APPROVAL,
                project.current_workflow_run_id,
                event_type="awaiting_script_approval",
            )

        return screenplay_row, result.warnings

    async def tweak(
        self,
        session: AsyncSession,
        project: ProjectORM,
        instruction: str,
        parameters: ScreenplayParameters | None = None,
        preserve: list[str] | None = None,
    ) -> tuple[ScreenplayVersionORM, list[str]]:
        current_payload = await self.get_latest(session, project.id)
        current = Screenplay.model_validate(current_payload)

        analysis_row = await self.get_analysis(session, project.id)
        effective_params = parameters or ScreenplayParameters.model_validate(
            analysis_row.parameters
        )

        if parameters:
            analysis_row.parameters = effective_params.model_dump(mode="json")

        next_version = current.version + 1
        ctx = AgentContext(
            project_id=project.id,
            workflow_run_id=project.current_workflow_run_id,
            inputs={
                "mode": "tweak",
                "current_screenplay": current.model_dump(mode="json"),
                "parameters": effective_params.model_dump(mode="json"),
                "instruction": instruction,
                "preserve": preserve or [],
                "version": next_version,
            },
        )
        result = await screenplay_agent.run(ctx)
        screenplay_row = await screenplay_agent.persist(session, project.id, result)

        if ProjectStatus(project.status) != ProjectStatus.AWAITING_SCRIPT_APPROVAL:
            await orchestration_engine.transition_project(
                session,
                project,
                ProjectStatus.AWAITING_SCRIPT_APPROVAL,
                project.current_workflow_run_id,
                event_type="screenplay_tweaked",
                payload={"version": next_version, "instruction": instruction},
            )
        else:
            # A tweak creates a new screenplay version but intentionally keeps
            # the project at the same approval gate.
            from app.models.orm import WorkflowEventORM

            session.add(
                WorkflowEventORM(
                    workflow_run_id=project.current_workflow_run_id,
                    project_id=project.id,
                    event_type="screenplay_tweaked",
                    from_state=ProjectStatus.AWAITING_SCRIPT_APPROVAL,
                    to_state=ProjectStatus.AWAITING_SCRIPT_APPROVAL,
                    payload={"version": next_version, "instruction": instruction},
                )
            )

        return screenplay_row, result.warnings

    async def get_latest(
        self,
        session: AsyncSession,
        project_id: UUID,
    ) -> dict:
        row = await self._latest_screenplay_version(session, project_id)
        if not row:
            raise AppError(
                code="SCREENPLAY_NOT_FOUND",
                message="No screenplay found.",
                status_code=404,
            )
        return row.payload

    async def _latest_screenplay_version(
        self,
        session: AsyncSession,
        project_id: UUID,
    ) -> ScreenplayVersionORM | None:
        result = await session.execute(
            select(ScreenplayVersionORM)
            .where(ScreenplayVersionORM.project_id == project_id)
            .order_by(ScreenplayVersionORM.version.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def approve(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> dict:
        if project.status != ProjectStatus.AWAITING_SCRIPT_APPROVAL:
            raise AppError(
                code="INVALID_PROJECT_STATE",
                message="Screenplay can only be approved when awaiting script approval.",
                status_code=409,
                details={"current_state": project.status},
            )

        row = await self._latest_screenplay_version(session, project.id)
        if not row:
            raise AppError(
                code="SCREENPLAY_NOT_FOUND",
                message="No screenplay to approve.",
                status_code=404,
            )

        row.approved = True
        await orchestration_engine.transition_project(
            session,
            project,
            ProjectStatus.PLANNING_PRODUCTION,
            project.current_workflow_run_id,
            event_type="screenplay_approved",
        )
        await session.flush()
        return row.payload


class SceneService:
    async def plan_scenes(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> list[dict]:
        screenplay = await screenplay_service.get_latest(session, project.id)

        ctx = AgentContext(
            project_id=project.id,
            workflow_run_id=project.current_workflow_run_id,
            inputs={"screenplay": screenplay},
        )
        result = await scene_planner_agent.run(ctx)
        rows = await scene_planner_agent.persist(session, project.id, result)
        await session.flush()
        return [r.payload for r in rows]

    async def list_scenes(
        self,
        session: AsyncSession,
        project_id: UUID,
    ) -> list[dict]:
        result = await session.execute(
            select(SceneORM)
            .where(SceneORM.project_id == project_id, SceneORM.deleted_at.is_(None))
            .order_by(SceneORM.created_at)
        )
        return [r.payload for r in result.scalars().all()]

    async def get_scene(
        self,
        session: AsyncSession,
        project_id: UUID,
        scene_id: UUID,
    ) -> dict:
        scene = await session.get(SceneORM, scene_id)
        if not scene or scene.project_id != project_id or scene.deleted_at:
            raise AppError(
                code="SCENE_NOT_FOUND", message="Scene not found.", status_code=404
            )
        return scene.payload


screenplay_service = ScreenplayService()
scene_service = SceneService()
