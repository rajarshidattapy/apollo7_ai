from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import checksum, get_storage
from app.domain.enums import GenerationStatus, ProjectStatus
from app.integrations.media_service.schemas import MediaWebhookPayload
from app.models.orm import GenerationJobORM, MediaAssetORM, ProjectORM
from app.orchestration.engine import orchestration_engine


class MediaWebhookHandler:
    async def handle(
        self,
        session: AsyncSession,
        payload: MediaWebhookPayload,
    ) -> GenerationJobORM:
        result = await session.execute(
            select(GenerationJobORM).where(GenerationJobORM.id == payload.request_id)
        )
        job = result.scalar_one_or_none()
        if not job:
            from app.core.errors import AppError

            raise AppError(code="JOB_NOT_FOUND", message="Generation job not found.", status_code=404)

        if job.status == GenerationStatus.COMPLETED:
            return job

        if payload.status == "failed":
            job.status = GenerationStatus.FAILED
            job.error = "Media service reported failure."
            await session.flush()
            return job

        storage = get_storage()
        output_asset_ids: list[UUID] = []

        for output in payload.outputs:
            # In production: download from signed URL. MVP stores placeholder metadata.
            asset = MediaAssetORM(
                project_id=job.project_id,
                scene_id=job.scene_id,
                asset_type=output.asset_type,
                storage_key=output.asset_url,
                mime_type=output.mime_type,
                checksum=output.checksum or checksum(output.asset_url.encode()),
                metadata_=output.model_dump(mode="json"),
            )
            session.add(asset)
            await session.flush()
            output_asset_ids.append(asset.id)

        job.status = GenerationStatus.COMPLETED
        job.output_asset_ids = [str(aid) for aid in output_asset_ids]
        job.provider_job_id = payload.provider_job_id

        project = await session.get(ProjectORM, job.project_id)
        if project and project.status == ProjectStatus.GENERATING_MEDIA:
            await orchestration_engine.transition_project(
                session,
                project,
                ProjectStatus.REVIEWING_MEDIA,
                project.current_workflow_run_id,
                event_type="media_generation_completed",
            )

        await session.flush()
        return job


media_webhook_handler = MediaWebhookHandler()
