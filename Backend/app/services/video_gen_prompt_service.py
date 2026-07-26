from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentContext
from app.agents.video_gen_prompt_agent import video_gen_prompt_agent
from app.core.errors import AppError
from app.domain.production_bible import ProjectProductionBible
from app.domain.video_gen_prompt import VideoGenPromptPackage
from app.models.orm import AgentRunORM, ProjectORM
from app.services.screenplay_service import screenplay_service


class VideoGenPromptService:
    async def generate(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> VideoGenPromptPackage:
        screenplay = await screenplay_service.get_latest(session, project.id)
        if not screenplay.get("scenes"):
            raise AppError(
                code="SCREENPLAY_INCOMPLETE",
                message="Latest screenplay has no scenes to convert into video prompts.",
                status_code=422,
            )

        style_bible = None
        raw = (project.creative_preferences or {}).get("production_bible")
        if raw:
            try:
                bible = ProjectProductionBible.model_validate(raw)
                style_bible = bible.style.model_dump(mode="json")
            except Exception:
                style_bible = None

        ctx = AgentContext(
            project_id=project.id,
            workflow_run_id=project.current_workflow_run_id,
            inputs={
                "screenplay": screenplay,
                "title": project.title,
                "style_bible": style_bible or {},
            },
        )
        result = await video_gen_prompt_agent.run(ctx)

        session.add(
            AgentRunORM(
                project_id=project.id,
                agent_name=video_gen_prompt_agent.name,
                model=result.model,
                prompt_version=result.prompt_version,
                output={
                    "scene_prompt_count": len(result.data.scene_prompts),
                    "character_prompt_count": len(result.data.character_prompts),
                    "total_duration_seconds": result.data.total_duration_seconds,
                },
                latency_ms=result.latency_ms,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
            )
        )
        # Cache on project creative preferences for later handoff to video MS
        prefs = dict(project.creative_preferences or {})
        prefs["video_gen_prompt"] = result.data.model_dump(mode="json")
        project.creative_preferences = prefs
        from sqlalchemy.orm.attributes import flag_modified

        flag_modified(project, "creative_preferences")
        await session.flush()
        return result.data

    async def get_cached(
        self,
        project: ProjectORM,
    ) -> VideoGenPromptPackage | None:
        raw = (project.creative_preferences or {}).get("video_gen_prompt")
        if not raw:
            return None
        return VideoGenPromptPackage.model_validate(raw)


video_gen_prompt_service = VideoGenPromptService()
