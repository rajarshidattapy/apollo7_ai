from uuid import UUID, uuid4

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.idempotency import build_idempotency_key
from app.core.storage import build_storage_key, checksum, get_storage
from app.domain.continuity import NegativeConstraints, SceneVisualPackage
from app.domain.enums import GenerationStatus, GenerationType
from app.integrations.media_service.cinematic_asset_service import (
    cinematic_asset_service_client,
)
from app.integrations.media_service.cinematic_audio_service import (
    cinematic_audio_service_client,
)
from app.integrations.media_service.schemas import (
    MediaGenerationInput,
    MediaGenerationRequest,
    MediaGenerationResponse,
)
from app.models.orm import GenerationJobORM, MediaAssetORM, SceneORM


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

        for job in jobs:
            try:
                response, asset = await self._send_to_openai(job.request_payload)
                job.provider_job_id = response.provider_job_id
                job.status = GenerationStatus(response.status)
                if asset is not None:
                    content, mime_type, asset_type, suffix = asset
                    key = build_storage_key(
                        project_id,
                        "scene-generation",
                        f"{job.id}{suffix}",
                    )
                    await get_storage().put(key, content, mime_type)
                    media = MediaAssetORM(
                        project_id=project_id,
                        scene_id=scene.id,
                        asset_type=asset_type,
                        storage_key=key,
                        mime_type=mime_type,
                        checksum=checksum(content),
                        metadata_={
                            "provider": "openai",
                            "provider_job_id": response.provider_job_id,
                            "generation_job_id": str(job.id),
                        },
                    )
                    session.add(media)
                    await session.flush()
                    job.output_asset_ids = [str(media.id)]
            except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                job.status = GenerationStatus.FAILED
                job.error = str(exc)[:2000]

        await session.flush()
        return jobs

    async def _send_to_openai(
        self,
        payload: dict,
    ) -> tuple[
        MediaGenerationResponse,
        tuple[bytes, str, str, str] | None,
    ]:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required for media generation.")
        job_type = GenerationType(payload["job_type"])
        media_input = payload.get("input") or {}
        prompt = str(media_input.get("prompt") or "")
        if media_input.get("negative_prompt"):
            prompt = f"{prompt}\n\nAvoid: {media_input['negative_prompt']}"

        if job_type in {
            GenerationType.CHARACTER_REFERENCE,
            GenerationType.STORYBOARD,
        }:
            image = await cinematic_asset_service_client.generate_image(prompt=prompt)
            return (
                MediaGenerationResponse(
                    provider_job_id=image.request_id or f"openai-image-{uuid4()}",
                    status=GenerationStatus.COMPLETED,
                ),
                (image.content, image.mime_type, job_type.value, ".png"),
            )

        if job_type in {
            GenerationType.NARRATION,
            GenerationType.CHARACTER_DIALOGUE,
        }:
            speech = await cinematic_audio_service_client.render(
                script=prompt,
                music=False,
            )
            if speech.content is None:
                raise ValueError("OpenAI speech returned no audio.")
            return (
                MediaGenerationResponse(
                    provider_job_id=speech.job_id,
                    status=GenerationStatus.COMPLETED,
                ),
                (speech.content, speech.mime_type, job_type.value, ".wav"),
            )

        if job_type in {
            GenerationType.VIDEO_SHOT,
            GenerationType.SCENE_COMPOSITION,
            GenerationType.FINAL_SCENE_RENDER,
        }:
            duration = float(media_input.get("duration_seconds") or 8)
            seconds = next(
                value for value in (4, 8, 12, 16, 20) if value >= min(duration, 20)
            )
            async with httpx.AsyncClient(
                base_url=settings.openai_api_base_url,
                timeout=120,
            ) as client:
                response = await client.post(
                    "/videos",
                    files=[
                        ("model", (None, settings.openai_video_model)),
                        ("prompt", (None, prompt)),
                        ("size", (None, "1920x1080")),
                        ("seconds", (None, str(seconds))),
                    ],
                    headers={
                        "Authorization": f"Bearer {settings.openai_api_key}",
                        "Accept": "application/json",
                    },
                )
                response.raise_for_status()
                result = response.json()
            provider_job_id = str(result.get("id") or "")
            if not provider_job_id:
                raise ValueError("OpenAI returned no video ID.")
            return (
                MediaGenerationResponse(
                    provider_job_id=provider_job_id,
                    status=GenerationStatus.QUEUED,
                ),
                None,
            )

        raise ValueError(f"{job_type.value} is unavailable in OpenAI-only media mode.")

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
