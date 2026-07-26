from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.dependencies import get_project_for_user
from app.domain.production import ProductionStage
from app.models.orm import (
    MediaAssetORM,
    ProductionTaskORM,
    ProjectORM,
)
from app.schemas.requests import ExportCreateRequest

router = APIRouter(prefix="/v1/projects/{project_id}", tags=["reviews", "exports"])


@router.get("/reviews")
async def list_reviews(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    from sqlalchemy import select

    from app.models.orm import CriticReviewORM, DirectorReviewORM

    director = await session.execute(
        select(DirectorReviewORM).where(DirectorReviewORM.project_id == project.id)
    )
    critic = await session.execute(
        select(CriticReviewORM).where(CriticReviewORM.project_id == project.id)
    )
    return {
        "director_reviews": [r.payload for r in director.scalars().all()],
        "critic_reviews": [r.payload for r in critic.scalars().all()],
    }


@router.get("/scenes/{scene_id}/reviews")
async def scene_reviews(
    scene_id: UUID,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    from sqlalchemy import select

    from app.models.orm import DirectorReviewORM

    result = await session.execute(
        select(DirectorReviewORM).where(
            DirectorReviewORM.project_id == project.id,
            DirectorReviewORM.scene_id == scene_id,
        )
    )
    return {"reviews": [r.payload for r in result.scalars().all()]}


@router.post("/exports", status_code=202)
async def create_export(
    data: ExportCreateRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    requested = data.format.lower()
    if requested not in {"audio", "video", "both"}:
        raise AppError(
            code="INVALID_EXPORT_FORMAT",
            message="Export format must be audio, video, or both.",
            status_code=422,
        )
    asset_types = {
        "audio": ("audio_master",),
        "video": ("provider_video_master", "final_scene_render"),
        "both": ("audio_master", "provider_video_master", "final_scene_render"),
    }[requested]
    result = await session.execute(
        select(MediaAssetORM)
        .where(
            MediaAssetORM.project_id == project.id,
            MediaAssetORM.asset_type.in_(asset_types),
        )
        .order_by(MediaAssetORM.created_at.desc())
    )
    found: dict[str, MediaAssetORM] = {}
    for media in result.scalars().all():
        family = "audio" if media.asset_type == "audio_master" else "video"
        found.setdefault(family, media)
    required = {"audio", "video"} if requested == "both" else {requested}
    ready = required.issubset(found)
    export_id = uuid4()
    files = {
        family: {
            "asset_id": str(media.id),
            "mime_type": media.mime_type,
            "url": f"/v1/projects/{project.id}/media-assets/{media.id}",
        }
        for family, media in found.items()
        if family in required
    }
    task = ProductionTaskORM(
        id=export_id,
        project_id=project.id,
        stage=ProductionStage.COMPLETED,
        operation="export_delivery",
        status="completed" if ready else "awaiting_media",
        provider="orpheus_export",
        purpose="final",
        idempotency_key=f"{project.id}:export:{export_id}",
        input_payload={"format": requested, "language": data.language},
        output_payload={"files": files},
    )
    session.add(task)
    await session.flush()
    return {
        "export_id": str(export_id),
        "status": task.status,
        "format": requested,
        "language": data.language,
        "files": files,
        "message": (
            "Export is ready."
            if ready
            else "Export is waiting for the requested final media."
        ),
    }


@router.get("/exports/{export_id}")
async def get_export(
    export_id: UUID,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    task = await session.get(ProductionTaskORM, export_id)
    if not task or task.project_id != project.id or task.operation != "export_delivery":
        raise AppError(
            code="EXPORT_NOT_FOUND",
            message="Export not found.",
            status_code=404,
        )
    return {
        "export_id": str(task.id),
        "status": task.status,
        **(task.input_payload or {}),
        **(task.output_payload or {}),
        "error": task.error,
    }
