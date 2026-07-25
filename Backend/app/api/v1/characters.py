from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import get_current_user_id
from app.dependencies import get_project_for_user
from app.models.orm import CharacterNormalizationJobORM, CharacterORM, ProjectORM
from app.schemas.requests import CharacterCastRequest, CharacterLockRequest
from app.services.character_persist_service import character_persist_service

router = APIRouter(prefix="/v1/projects/{project_id}/characters", tags=["characters"])


@router.post("/extract")
async def extract_characters(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    raise AppError(
        code="NOT_IMPLEMENTED",
        message="Casting Agent extraction not yet implemented.",
        status_code=501,
    )


@router.post("/lock")
async def lock_character(
    data: CharacterLockRequest,
    project: ProjectORM = Depends(get_project_for_user),
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> dict:
    job = await session.get(CharacterNormalizationJobORM, data.job_id)
    if (
        job is None
        or job.owner_id != user_id
        or job.project_id != project.id
    ):
        raise AppError(code="JOB_NOT_FOUND", message="Character job not found.", status_code=404)

    return await character_persist_service.lock_character(
        session,
        job=job,
        name=data.name,
        role=data.role,
        notes=data.notes,
    )


@router.get("")
async def list_characters(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    result = await session.execute(
        select(CharacterORM).where(
            CharacterORM.project_id == project.id,
            CharacterORM.deleted_at.is_(None),
        )
    )
    return [r.payload for r in result.scalars().all()]


@router.get("/{character_id}")
async def get_character(
    character_id: UUID,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    character = await session.get(CharacterORM, character_id)
    if not character or character.project_id != project.id or character.deleted_at is not None:
        raise AppError(code="CHARACTER_NOT_FOUND", message="Character not found.", status_code=404)
    return character.payload


@router.post("/{character_id}/cast")
async def cast_character(
    character_id: UUID,
    data: CharacterCastRequest,
    project: ProjectORM = Depends(get_project_for_user),
) -> dict:
    raise AppError(
        code="NOT_IMPLEMENTED",
        message="Character casting not yet implemented.",
        status_code=501,
    )
