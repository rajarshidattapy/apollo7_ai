from uuid import UUID, uuid4

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.errors import AppError
from app.core.idempotency import build_idempotency_key
from app.domain.enums import GenerationStatus, GenerationType
from app.domain.continuity import NegativeConstraints, SceneVisualPackage
from app.domain.enums import GenerationStatus, GenerationType
from app.integrations.media_service.schemas import (
    MediaGenerationInput,
    MediaGenerationRequest,
    MediaGenerationResponse,
)
from app.models.orm import GenerationJobORM, SceneORM


class GenerationService:
    async def create_scene_jobs(
        self,
        session: AsyncSession,
        project_id: UUID,
        scene: SceneORM,
        job_types: list[GenerationType],
    ) -> list[GenerationJobORM]:
        jobs: list[GenerationJobORM] = []
        raw_package = (scene.payload or {}).get("visual_package") or {}
        visual_package: SceneVisualPackage | None = None
        if raw_package:
            try:
                visual_package = SceneVisualPackage.model_validate(raw_package)
            except Exception:
                visual_package = None

        for job_type in job_types:
            idempotency_key = build_idempotency_key(
                project_id, f"generate:{scene.id}:{job_type}", str(uuid4())
            )
            media_input = MediaGenerationInput(
                prompt=f"Generate {job_type} for scene {scene.payload.get('title', '')}",
                language="en",
                duration_seconds=(scene.payload or {}).get("expected_duration_seconds"),
                negative_constraints=(
                    visual_package.negative_constraints
                    if visual_package
                    else NegativeConstraints()
                ),
            )
            if visual_package:
                media_input.continuity = visual_package.continuity
                media_input.final_audio = visual_package.final_audio
                if visual_package.shots:
                    shot = visual_package.shots[0]
                    media_input.shot_plan = shot
                    media_input.start_keyframe = shot.start_keyframe
                    media_input.end_keyframe = shot.end_keyframe
                    media_input.negative_constraints = shot.negative_constraints
            media_input.negative_prompt = media_input.build_negative_prompt() or None

            request_payload = MediaGenerationRequest(
                request_id=uuid4(),
                project_id=project_id,
                scene_id=scene.id,
                job_type=job_type,
                input=media_input,
                callback_url=f"http://localhost:{settings.app_port}/v1/webhooks/media",
                metadata={
                    "scene_version": scene.version,
                    "has_visual_package": visual_package is not None,
                    "shot_count": len(visual_package.shots) if visual_package else 0,
                },
            ).model_dump(mode="json")

            job = GenerationJobORM(
                id=request_payload["request_id"],
                project_id=project_id,
                scene_id=scene.id,
                job_type=job_type,
                status=GenerationStatus.QUEUED,
                request_payload=request_payload,
                idempotency_key=idempotency_key,
            )
            session.add(job)
            jobs.append(job)

        await session.flush()

        async with httpx.AsyncClient(timeout=30.0) as client:
            for job in jobs:
                try:
                    response = await self._send_to_media_service(client, job.request_payload)
                    job.provider_job_id = response.provider_job_id
                    job.status = GenerationStatus(response.status)
                except httpx.HTTPError as exc:
                    job.status = GenerationStatus.FAILED
                    job.error = str(exc)

        await session.flush()
        return jobs

    async def _send_to_media_service(
        self,
        client: httpx.AsyncClient,
        payload: dict,
    ) -> MediaGenerationResponse:
        headers = {"Content-Type": "application/json"}
        if settings.media_service_token:
            headers["Authorization"] = f"Bearer {settings.media_service_token}"
        headers["Idempotency-Key"] = payload["request_id"]

        response = await client.post(
            f"{settings.media_service_base_url}/v1/generations",
            json=payload,
            headers=headers,
        )
        if response.status_code == 404:
            return MediaGenerationResponse(
                provider_job_id=f"mock-{payload['request_id']}",
                status="queued",
            )
        response.raise_for_status()
        return MediaGenerationResponse(**response.json())

    async def get_scene_jobs(
        self,
        session: AsyncSession,
        scene_id: UUID,
    ) -> list[GenerationJobORM]:
        from sqlalchemy import select

        result = await session.execute(
            select(GenerationJobORM).where(GenerationJobORM.scene_id == scene_id)
        )
        return list(result.scalars().all())


generation_service = GenerationService()
