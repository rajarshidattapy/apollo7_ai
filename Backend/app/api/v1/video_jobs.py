"""Clerk-protected proxy to the Scene / Video Generation microservice."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import get_current_user_id
from app.dependencies import get_project_for_user
from app.integrations.video_service import video_service_client
from app.models.orm import ProjectORM, VideoJobORM
from app.services.project_service import project_service
from app.services.video_job_assembler import video_job_assembler

router = APIRouter(tags=["video-jobs"])

MAX_AUDIO_BYTES = 50 * 1024 * 1024
MAX_REFERENCE_BYTES = 20 * 1024 * 1024


def _idempotency(key: str | None) -> str:
    return (key or "").strip() or f"backend-{uuid4()}"


async def _owned_job(
    session: AsyncSession, job_id: str, user_id: str
) -> VideoJobORM:
    job = await session.get(VideoJobORM, job_id)
    if job is None or job.owner_id != user_id:
        raise AppError(code="JOB_NOT_FOUND", message="Video job not found.", status_code=404)
    return job


async def _persist_accepted(
    session: AsyncSession,
    *,
    accepted: dict[str, Any],
    project_id: UUID,
    user_id: str,
) -> str:
    job_id = str(accepted.get("job_id") or "").strip()
    if not job_id:
        raise AppError(
            code="VIDEO_SERVICE_ERROR",
            message="Video microservice did not return a job_id.",
            status_code=502,
        )
    existing = await session.get(VideoJobORM, job_id)
    if existing is None:
        session.add(
            VideoJobORM(
                job_id=job_id,
                project_id=project_id,
                owner_id=user_id,
                status=str(accepted.get("status") or "accepted"),
                stage=None,
                snapshot=accepted,
            )
        )
    else:
        existing.project_id = project_id
        existing.owner_id = user_id
        existing.status = str(accepted.get("status") or existing.status)
        existing.snapshot = accepted
    await session.flush()
    return job_id


@router.post(
    "/v1/projects/{project_id}/video-jobs",
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_video_job_from_project(
    project: ProjectORM = Depends(get_project_for_user),
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    """Assemble create body from screenplay + locked cast, then proxy upstream."""
    body = await video_job_assembler.build_from_project(session, project)
    key = _idempotency(idempotency_key)
    accepted = await video_service_client.create_job(body, idempotency_key=key[:200])
    job_id = await _persist_accepted(
        session, accepted=accepted, project_id=project.id, user_id=user_id
    )
    return {
        **accepted,
        "project_id": str(project.id),
        "status_url": f"/v1/video-jobs/{job_id}",
    }


@router.post("/v1/video-jobs", status_code=status.HTTP_202_ACCEPTED)
async def create_video_job_passthrough(
    body: dict[str, Any],
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    """Passthrough create for smoke tests / client-built bodies."""
    project_blob = body.get("project") if isinstance(body.get("project"), dict) else {}
    project_id_raw = str(project_blob.get("project_id") or "").strip()
    if not project_id_raw:
        raise AppError(
            code="PROJECT_ID_REQUIRED",
            message="project.project_id is required.",
            status_code=400,
        )
    try:
        project_id = UUID(project_id_raw)
    except ValueError as exc:
        raise AppError(
            code="INVALID_PROJECT_ID",
            message="project.project_id must be a UUID.",
            status_code=400,
        ) from exc

    await project_service._get_owned(session, project_id, user_id)
    key = _idempotency(idempotency_key)
    accepted = await video_service_client.create_job(body, idempotency_key=key[:200])
    job_id = await _persist_accepted(
        session, accepted=accepted, project_id=project_id, user_id=user_id
    )
    return {
        **accepted,
        "project_id": str(project_id),
        "status_url": f"/v1/video-jobs/{job_id}",
    }


@router.get("/v1/video-jobs/{job_id}")
async def get_video_job(
    job_id: str,
    request: Request,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> Response:
    job = await _owned_job(session, job_id, user_id)
    if_none_match = request.headers.get("If-None-Match")
    status_code, payload, upstream_headers = await video_service_client.get_job(
        job_id, if_none_match=if_none_match
    )
    headers = {k: v for k, v in upstream_headers.items()}
    if status_code == 304:
        return Response(status_code=304, headers=headers)

    assert payload is not None
    job.status = str(payload.get("status") or job.status)
    job.stage = str(payload.get("stage") or "") or job.stage
    job.snapshot = payload
    await session.flush()

    return JSONResponse(payload, headers=headers)


@router.post("/v1/video-jobs/{job_id}/resume", status_code=status.HTTP_202_ACCEPTED)
async def resume_video_job(
    job_id: str,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    await _owned_job(session, job_id, user_id)
    return await video_service_client.resume(
        job_id, idempotency_key=_idempotency(idempotency_key)[:200]
    )


@router.post("/v1/video-jobs/{job_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
async def cancel_video_job(
    job_id: str,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    job = await _owned_job(session, job_id, user_id)
    result = await video_service_client.cancel(
        job_id, idempotency_key=_idempotency(idempotency_key)[:200]
    )
    job.status = str(result.get("status") or "cancelled")
    await session.flush()
    return result


@router.post(
    "/v1/video-jobs/{job_id}/scenes/{scene_id}/assets/{asset_id}/revisions",
    status_code=status.HTTP_202_ACCEPTED,
)
async def revise_scene_asset(
    job_id: str,
    scene_id: str,
    asset_id: str,
    instruction: str = Form(...),
    expected_scene_version: int = Form(...),
    expected_asset_version: int = Form(...),
    reference_image: UploadFile | None = File(default=None),
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    await _owned_job(session, job_id, user_id)
    ref_name = None
    ref_bytes = None
    ref_type = None
    if reference_image is not None:
        ref_bytes = await reference_image.read()
        if len(ref_bytes) > MAX_REFERENCE_BYTES:
            raise AppError(
                code="REFERENCE_TOO_LARGE",
                message="Reference image exceeds 20 MB limit.",
                status_code=400,
            )
        ref_name = reference_image.filename or "reference.png"
        ref_type = reference_image.content_type or "image/png"

    return await video_service_client.revise_asset(
        job_id,
        scene_id,
        asset_id,
        instruction=instruction,
        expected_scene_version=expected_scene_version,
        expected_asset_version=expected_asset_version,
        idempotency_key=_idempotency(idempotency_key)[:200],
        reference_filename=ref_name,
        reference_content=ref_bytes,
        reference_content_type=ref_type,
    )


@router.post(
    "/v1/video-jobs/{job_id}/scenes/{scene_id}/audio",
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_scene_audio(
    job_id: str,
    scene_id: str,
    audio: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    await _owned_job(session, job_id, user_id)
    content = await audio.read()
    if not content:
        raise AppError(code="EMPTY_AUDIO", message="Audio upload is empty.", status_code=400)
    if len(content) > MAX_AUDIO_BYTES:
        raise AppError(
            code="AUDIO_TOO_LARGE",
            message="Audio exceeds 50 MB limit.",
            status_code=400,
        )
    return await video_service_client.upload_audio(
        job_id,
        scene_id,
        filename=audio.filename or "scene.wav",
        content=content,
        content_type=audio.content_type or "audio/wav",
        idempotency_key=_idempotency(idempotency_key)[:200],
    )


@router.post(
    "/v1/video-jobs/{job_id}/scenes/{scene_id}/approve",
    status_code=status.HTTP_202_ACCEPTED,
)
async def approve_scene(
    job_id: str,
    scene_id: str,
    body: dict[str, Any],
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor_id: str | None = Header(default=None, alias="X-Orpheus-Actor-Id"),
) -> dict[str, Any]:
    await _owned_job(session, job_id, user_id)
    return await video_service_client.approve_scene(
        job_id,
        scene_id,
        body,
        idempotency_key=_idempotency(idempotency_key)[:200],
        actor_id=(actor_id or "").strip() or user_id,
    )


@router.post(
    "/v1/video-jobs/{job_id}/scenes/{scene_id}/video/retry",
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_scene_video(
    job_id: str,
    scene_id: str,
    body: dict[str, Any] | None = None,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    await _owned_job(session, job_id, user_id)
    return await video_service_client.retry_video(
        job_id,
        scene_id,
        body or {"instruction": None},
        idempotency_key=_idempotency(idempotency_key)[:200],
    )


@router.get("/v1/video-jobs/{job_id}/assets/{asset_id}")
async def get_video_asset(
    job_id: str,
    asset_id: str,
    request: Request,
    version: int | None = None,
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> Response:
    await _owned_job(session, job_id, user_id)
    body, content_type, status_code, passthrough = await video_service_client.get_asset_bytes(
        job_id,
        asset_id,
        version=version,
        range_header=request.headers.get("Range"),
    )
    return Response(
        content=body,
        status_code=status_code,
        media_type=content_type,
        headers=passthrough,
    )
