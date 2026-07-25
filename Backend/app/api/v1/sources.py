from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user_id
from app.dependencies import get_project_for_user
from app.models.orm import ProjectORM
from app.schemas.common import SourceCreateTextRequest, SourceResponse
from app.services.source_service import source_service

router = APIRouter(prefix="/v1/projects/{project_id}/sources", tags=["sources"])


@router.post("", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def add_source_text(
    data: SourceCreateTextRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> SourceResponse:
    return await source_service.add_text(session, project, data)


@router.post("/upload", response_model=SourceResponse, status_code=status.HTTP_201_CREATED)
async def upload_source(
    file: UploadFile = File(...),
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> SourceResponse:
    content = await file.read()
    return await source_service.add_file(
        session,
        project,
        file.filename or "upload",
        file.content_type or "application/octet-stream",
        content,
    )


@router.get("", response_model=list[SourceResponse])
async def list_sources(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> list[SourceResponse]:
    return await source_service.list_sources(session, project.id)
