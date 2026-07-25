from uuid import UUID

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user_id
from app.services.project_service import project_service


async def get_project_for_user(
    project_id: UUID,
    owner_id: UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
):
    return await project_service._get_owned(session, project_id, owner_id)
