"""Project-scoped media asset downloads (Clerk-protected)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.core.storage import get_storage
from app.dependencies import get_project_for_user
from app.models.orm import MediaAssetORM, ProjectORM

router = APIRouter(
    prefix="/v1/projects/{project_id}/media-assets",
    tags=["media-assets"],
)


@router.get("/{asset_id}")
async def get_media_asset(
    asset_id: UUID,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> Response:
    media = await session.get(MediaAssetORM, asset_id)
    if not media or media.project_id != project.id:
        raise AppError(code="ASSET_NOT_FOUND", message="Media asset not found.", status_code=404)

    try:
        body = await get_storage().get(media.storage_key)
    except FileNotFoundError as exc:
        raise AppError(
            code="ASSET_NOT_FOUND",
            message="Media asset file missing from storage.",
            status_code=404,
        ) from exc

    return Response(
        content=body,
        media_type=media.mime_type or "application/octet-stream",
        headers={"Cache-Control": "private, max-age=300"},
    )
