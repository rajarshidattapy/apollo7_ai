import asyncio
from typing import ClassVar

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
            logger.exception("Story pipeline failed")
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
    except Exception:  # noqa: BLE001
        logger.warning("Redis unavailable — running story pipeline inline.")
        await run_story_pipeline({}, project_id, workflow_run_id)


async def run_cinematic_orchestration(
    ctx: dict,
    project_id: str,
    owner_id: str,
) -> None:
    del ctx
    from uuid import UUID

    from app.domain.production import AutopilotMode, ProductionStage
    from app.services.cinematic_service import cinematic_production_service

    project_uuid = UUID(project_id)
    owner_uuid = UUID(owner_id)
    deadline = (
        asyncio.get_running_loop().time()
        + settings.cinematic_orchestrator_max_seconds
    )
    while asyncio.get_running_loop().time() < deadline:
        async with AsyncSessionLocal() as session:
            try:
                snapshot = await cinematic_production_service.sync(
                    session,
                    project_uuid,
                    owner_uuid,
                )
                await session.commit()
            except Exception:
                await session.rollback()
                logger.exception(
                    "Cinematic orchestration failed for project %s",
                    project_id,
                )
                return
        if snapshot.stage in {
            ProductionStage.COMPLETED,
            ProductionStage.NEEDS_ATTENTION,
            ProductionStage.FINAL_CUT_REVIEW,
        }:
            return
        if (
            snapshot.pending_gate is not None
            and snapshot.autopilot_mode != AutopilotMode.AUTOPILOT
        ):
            return
        await asyncio.sleep(settings.cinematic_orchestrator_poll_seconds)
    logger.warning(
        "Cinematic orchestration reached its time limit for project %s",
        project_id,
    )


async def enqueue_cinematic_orchestration(
    project_id: str,
    owner_id: str,
) -> bool:
    try:
        redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        await redis.enqueue_job(
            "run_cinematic_orchestration",
            project_id,
            owner_id,
        )
        await redis.aclose()
        return True
    except Exception:  # noqa: BLE001
        logger.warning(
            "Redis unavailable — cinematic progress will continue on the next "
            "API sync instead of a durable background worker."
        )
        return False


class WorkerSettings:
    functions: ClassVar[list] = [
        run_story_pipeline,
        run_cinematic_orchestration,
    ]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    job_timeout = settings.cinematic_orchestrator_max_seconds + 60
