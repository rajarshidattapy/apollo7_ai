from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.dependencies import get_project_for_user
from app.models.orm import ProjectORM
from app.schemas.common import SourceResponse
from app.services.source_service import source_service

router = APIRouter(prefix="/v1/projects/{project_id}", tags=["script-upload"])


@router.post(
    "/upload-script-file",
    response_model=SourceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_script_file(
    file: UploadFile = File(..., description="Script file: .txt, .docx, or .pdf"),
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> SourceResponse:
    """
    Upload a script file (.txt / .docx / .pdf), parse it to plain text,
    and store it as the project source for screenplay / video-gen flows.
    """
    content = await file.read()
    return await source_service.upload_script_file(
        session,
        project,
        filename=file.filename or "script.txt",
        mime_type=file.content_type,
        content=content,
    )
