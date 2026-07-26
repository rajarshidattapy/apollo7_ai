"""Clerk-protected proxy to the Character Normalization microservice."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, Header, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import get_current_user_id
from app.integrations.character_service import character_service_client
from app.models.orm import CharacterNormalizationJobORM, MediaAssetORM
from app.services.character_persist_service import character_persist_service
from app.services.project_service import project_service

router = APIRouter(prefix="/v1/character-jobs", tags=["character-jobs"])

ALLOWED_ASSET_NAMES = {"source", "normalized", "angle_grid"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def create_character_job(
    image: UploadFile = File(...),
    project_id: UUID = Form(...),
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    await project_service._get_owned(session, project_id, user_id)

    if not image.content_type or not image.content_type.startswith("image/"):
        raise AppError(
            code="INVALID_IMAGE",
            message="Upload must be an image (PNG, JPEG, or WebP).",
            status_code=400,
        )

    content = await image.read()
    if not content:
        raise AppError(code="INVALID_IMAGE", message="Empty image upload.", status_code=400)
    if len(content) > MAX_UPLOAD_BYTES:
        raise AppError(
            code="INVALID_IMAGE",
            message="Image exceeds 20 MB limit.",
            status_code=400,
        )

    key = (idempotency_key or "").strip() or f"backend-{uuid4()}"
    accepted = await character_service_client.create_job(
        filename=image.filename or "character.png",
        content=content,
        content_type=image.content_type,
        idempotency_key=key[:200],
    )
    job_id = str(accepted.get("job_id", ""))
    if not job_id:
        raise AppError(
            code="CHARACTER_SERVICE_ERROR",
            message="Character microservice did not return a job_id.",
            status_code=502,
        )

    existing = await session.get(CharacterNormalizationJobORM, job_id)
    if existing is None:
        session.add(
            CharacterNormalizationJobORM(
                job_id=job_id,
                project_id=project_id,
                owner_id=user_id,
                status=str(accepted.get("status") or "queued"),
                asset_ids={},
            )
        )
    else:
        existing.project_id = project_id
        existing.owner_id = user_id
        existing.status = str(accepted.get("status") or existing.status)
    await session.flush()

    return {
        **accepted,
        "project_id": str(project_id),
        "status_url": f"/v1/character-jobs/{job_id}",
        "costs_url": f"/v1/character-jobs/{job_id}/costs",
    }


@router.get("/{job_id}")
async def get_character_job(
    job_id: str,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    job = await session.get(CharacterNormalizationJobORM, job_id)
    if job is None or job.owner_id != user_id:
        raise AppError(code="JOB_NOT_FOUND", message="Character job not found.", status_code=404)

    payload = await character_service_client.get_job(job_id)
    job = await character_persist_service.ingest_if_needed(
        session, job=job, upstream=payload
    )
    return character_persist_service.rewrite_payload_assets(
        payload, job, fallback_job_id=job_id
    )


@router.get("/{job_id}/assets/{asset_name}")
async def get_character_job_asset(
    job_id: str,
    asset_name: str,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> Response:
    if asset_name not in ALLOWED_ASSET_NAMES:
        raise AppError(
            code="ASSET_NOT_FOUND",
            message="Unknown asset name.",
            status_code=404,
            details={"allowed": sorted(ALLOWED_ASSET_NAMES)},
        )

    job = await session.get(CharacterNormalizationJobORM, job_id)
    if job is None or job.owner_id != user_id:
        raise AppError(code="JOB_NOT_FOUND", message="Character job not found.", status_code=404)

    # Prefer ingested Backend storage when available.
    media_id = (job.asset_ids or {}).get(asset_name)
    if media_id:
        media = await session.get(MediaAssetORM, UUID(media_id))
        if media and media.project_id == job.project_id:
            from app.core.storage import get_storage

            try:
                body = await get_storage().get(media.storage_key)
            except FileNotFoundError as exc:
                raise AppError(
                    code="ASSET_NOT_FOUND",
                    message="Stored character asset missing.",
                    status_code=404,
                ) from exc
            return Response(
                content=body,
                media_type=media.mime_type or "image/png",
                headers={"Cache-Control": "private, max-age=300"},
            )

    body, content_type = await character_service_client.get_asset_bytes(job_id, asset_name)
    return Response(
        content=body,
        media_type=content_type,
        headers={"Cache-Control": "private, max-age=300"},
    )
