from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.dependencies import get_project_for_user
from app.models.orm import ProjectORM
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
) -> dict:
    raise AppError(
        code="NOT_IMPLEMENTED",
        message="Final export assembly not yet implemented.",
        status_code=501,
        details={"format": data.format, "language": data.language},
    )


@router.get("/exports/{export_id}")
async def get_export(export_id: UUID) -> dict:
    raise AppError(
        code="NOT_IMPLEMENTED",
        message="Export tracking not yet implemented.",
        status_code=501,
        details={"export_id": str(export_id)},
    )
