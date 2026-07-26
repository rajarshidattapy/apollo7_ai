"""Persist completed character-normalization assets into Backend storage + DB."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.storage import build_storage_key, checksum, get_storage
from app.domain.character import CharacterProfile, VisualIdentity, VoiceIdentity
from app.integrations.character_service import character_service_client
from app.models.orm import (
    CharacterNormalizationJobORM,
    CharacterORM,
    MediaAssetORM,
)

ASSET_TYPES = {
    "source": "character_source",
    "normalized": "character_normalized",
    "angle_grid": "character_angle_grid",
}
REQUIRED_ASSETS = ("source", "normalized", "angle_grid")
SUCCESS_STATUSES = frozenset({"completed", "completed_with_warnings"})


def media_asset_url(project_id: UUID, asset_id: UUID) -> str:
    return f"/v1/projects/{project_id}/media-assets/{asset_id}"


class CharacterPersistService:
    async def ensure_job_for_lock(
        self,
        session: AsyncSession,
        *,
        job_id: str,
        project_id: UUID,
        user_id: str,
    ) -> CharacterNormalizationJobORM:
        """Resolve a character job for lock: local row or claim a completed upstream job."""
        job_id = job_id.strip()
        if not job_id:
            raise AppError(
                code="JOB_NOT_FOUND",
                message="Character job not found.",
                status_code=404,
            )

        job = await session.get(CharacterNormalizationJobORM, job_id)
        if job is not None and job.owner_id != user_id:
            raise AppError(
                code="JOB_NOT_FOUND",
                message="Character job not found.",
                status_code=404,
            )

        if job is not None and job.project_id != project_id:
            # Same owner locking into casting project — rebind.
            job.project_id = project_id

        if job is None:
            try:
                upstream = await character_service_client.get_job(job_id)
            except AppError as exc:
                upstream_status = None
                if isinstance(exc.details, dict):
                    upstream_status = exc.details.get("upstream_status")
                if upstream_status == 401:
                    raise AppError(
                        code="CHARACTER_SERVICE_UNAUTHORIZED",
                        message=(
                            "Character App rejected the Backend token (401). "
                            "Refresh CHARACTER_SERVICE_TOKEN in Backend/.env "
                            "(databricks auth token orpheus-character-dev) and restart Backend."
                        ),
                        status_code=502,
                        details=exc.details,
                    ) from exc
                raise AppError(
                    code="JOB_NOT_FOUND",
                    message=(
                        "Character job not found on the Backend or Character App. "
                        "Re-open the lock session and upload a new still."
                    ),
                    status_code=404,
                    details=exc.details,
                ) from exc

            status = str(upstream.get("status") or "")
            if status not in SUCCESS_STATUSES:
                raise AppError(
                    code="JOB_NOT_READY",
                    message="Character job is not completed yet.",
                    status_code=409,
                    details={"status": status},
                )

            job = CharacterNormalizationJobORM(
                job_id=job_id,
                project_id=project_id,
                owner_id=user_id,
                status=status,
                asset_ids={},
            )
            session.add(job)
            await session.flush()
            await self.ingest_if_needed(session, job=job, upstream=upstream)
            return job

        # Local row exists — refresh ingest from upstream when needed.
        if job.ingested_at is None or not all(
            (job.asset_ids or {}).get(n) for n in REQUIRED_ASSETS
        ):
            try:
                upstream = await character_service_client.get_job(job_id)
            except AppError as exc:
                raise AppError(
                    code="JOB_NOT_FOUND",
                    message=(
                        "Character job is missing upstream. "
                        "Re-open the lock session and upload a new still."
                    ),
                    status_code=404,
                    details=exc.details,
                ) from exc
            await self.ingest_if_needed(session, job=job, upstream=upstream)

        return job

    async def ingest_if_needed(
        self,
        session: AsyncSession,
        *,
        job: CharacterNormalizationJobORM,
        upstream: dict[str, Any],
    ) -> CharacterNormalizationJobORM:
        """Download completed assets once; idempotent if already ingested."""
        status = str(upstream.get("status") or "")
        job.status = status

        if status not in SUCCESS_STATUSES:
            await session.flush()
            return job

        if job.ingested_at is not None and all(
            job.asset_ids.get(name) for name in REQUIRED_ASSETS
        ):
            await session.flush()
            return job

        assets = upstream.get("assets")
        if not isinstance(assets, dict):
            await session.flush()
            return job

        storage = get_storage()
        asset_ids: dict[str, str] = dict(job.asset_ids or {})

        for name in REQUIRED_ASSETS:
            if asset_ids.get(name):
                continue
            meta = assets.get(name)
            if not isinstance(meta, dict):
                continue

            body, content_type = await character_service_client.get_asset_bytes(
                job.job_id, name
            )
            mime = content_type.split(";")[0].strip() or "image/png"
            if not mime.startswith("image/"):
                mime = "image/png"

            key = build_storage_key(job.project_id, "characters", f"{name}.png")
            await storage.put(key, body, mime)

            media = MediaAssetORM(
                project_id=job.project_id,
                scene_id=None,
                asset_type=ASSET_TYPES[name],
                storage_key=key,
                mime_type=mime,
                checksum=checksum(body),
                metadata_={
                    "job_id": job.job_id,
                    "role": name,
                    "sha256": meta.get("sha256"),
                    "volume_uri": meta.get("volume_uri"),
                    "bytes": len(body),
                },
            )
            session.add(media)
            await session.flush()
            asset_ids[name] = str(media.id)

        job.asset_ids = asset_ids
        if all(asset_ids.get(name) for name in REQUIRED_ASSETS):
            job.ingested_at = datetime.now(timezone.utc)
        await session.flush()
        return job

    def rewrite_payload_assets(
        self,
        payload: dict[str, Any],
        job: CharacterNormalizationJobORM | None,
        *,
        fallback_job_id: str,
    ) -> dict[str, Any]:
        """Prefer durable media-asset URLs after ingest; else job proxy."""
        assets = payload.get("assets")
        if not isinstance(assets, dict):
            return payload

        rewritten: dict[str, Any] = {}
        for name, asset in assets.items():
            if not isinstance(asset, dict):
                rewritten[name] = asset
                continue
            item = dict(asset)
            media_id = None
            if job and job.asset_ids:
                media_id = job.asset_ids.get(name)
            if media_id and job is not None:
                item["files_api_url"] = media_asset_url(job.project_id, UUID(media_id))
                item["media_asset_id"] = media_id
            else:
                item["files_api_url"] = (
                    f"/v1/character-jobs/{fallback_job_id}/assets/{name}"
                )
            rewritten[name] = item

        out = {**payload, "assets": rewritten}
        if job is not None:
            out["project_id"] = str(job.project_id)
            out["ingested"] = job.ingested_at is not None
            out["asset_ids"] = job.asset_ids or {}
            if job.character_id:
                out["character_id"] = str(job.character_id)
        return out

    async def lock_character(
        self,
        session: AsyncSession,
        *,
        job: CharacterNormalizationJobORM,
        name: str,
        role: str,
        notes: str | None = None,
    ) -> dict[str, Any]:
        if job.character_id is not None:
            existing = await session.get(CharacterORM, job.character_id)
            if existing and existing.deleted_at is None:
                return self._lock_response(existing, job)

        if job.ingested_at is None or not all(
            (job.asset_ids or {}).get(n) for n in REQUIRED_ASSETS
        ):
            raise AppError(
                code="ASSETS_NOT_READY",
                message="Character assets are not ingested yet. Wait for generation to finish.",
                status_code=409,
            )

        character_id = uuid4()
        ref_ids = [UUID(job.asset_ids[n]) for n in REQUIRED_ASSETS]
        visual_desc = (notes or "").strip() or (
            "Director-normalized identity plate and eight-angle reference grid."
        )
        profile = CharacterProfile(
            id=character_id,
            project_id=job.project_id,
            canonical_name=name.strip(),
            role=role.strip(),
            age_description=None,
            personality_traits=[],
            motivations=[],
            relationships=[],
            speaking_style="",
            cultural_context=None,
            visual_identity=VisualIdentity(description=visual_desc),
            voice_identity=VoiceIdentity(description=""),
            continuity_rules=[],
            reference_asset_ids=ref_ids,
            version=1,
        )
        payload = profile.model_dump(mode="json")
        payload["job_id"] = job.job_id
        if notes:
            payload["notes"] = notes.strip()

        character = CharacterORM(
            id=character_id,
            project_id=job.project_id,
            version=1,
            payload=payload,
            approved=True,
        )
        session.add(character)
        await session.flush()

        job.character_id = character.id
        await session.flush()
        return self._lock_response(character, job)

    def _lock_response(
        self,
        character: CharacterORM,
        job: CharacterNormalizationJobORM,
    ) -> dict[str, Any]:
        assets = {
            name: media_asset_url(job.project_id, UUID(asset_id))
            for name, asset_id in (job.asset_ids or {}).items()
            if asset_id
        }
        return {
            "character": character.payload,
            "character_id": str(character.id),
            "project_id": str(job.project_id),
            "job_id": job.job_id,
            "approved": character.approved,
            "assets": assets,
            "asset_ids": job.asset_ids or {},
        }


character_persist_service = CharacterPersistService()
