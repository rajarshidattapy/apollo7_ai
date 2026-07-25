from arq import create_pool
from arq.connections import RedisSettings

from app.config import settings
from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.models.orm import ProjectORM, WorkflowRunORM
from app.services.screenplay_service import screenplay_service

logger = get_logger(__name__)


async def run_story_pipeline(ctx: dict, project_id: str, workflow_run_id: str) -> None:
    from uuid import UUID

    async with AsyncSessionLocal() as session:
        project = await session.get(ProjectORM, UUID(project_id))
        if not project:
            logger.error("Project not found for pipeline: %s", project_id)
            return

        project.current_workflow_run_id = UUID(workflow_run_id)
        try:
            await screenplay_service.analyze(session, project)
            await screenplay_service.generate(session, project)
            run = await session.get(WorkflowRunORM, UUID(workflow_run_id))
            if run:
                run.current_stage = "script_approval"
            await session.commit()
            logger.info("Story pipeline completed for project %s", project_id)
        except Exception as exc:
            await session.rollback()
            logger.exception("Story pipeline failed: %s", exc)
            async with AsyncSessionLocal() as err_session:
                project = await err_session.get(ProjectORM, UUID(project_id))
                run = await err_session.get(WorkflowRunORM, UUID(workflow_run_id))
                if project:
                    project.status = "FAILED"
                if run:
                    run.status = "failed"
                    run.error = str(exc)
                await err_session.commit()


async def enqueue_story_pipeline(project_id: str, workflow_run_id: str) -> None:
    try:
        redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        await redis.enqueue_job("run_story_pipeline", project_id, workflow_run_id)
        await redis.aclose()
    except Exception:
        logger.warning("Redis unavailable — running story pipeline inline.")
        await run_story_pipeline({}, project_id, workflow_run_id)


class WorkerSettings:
    functions = [run_story_pipeline]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
