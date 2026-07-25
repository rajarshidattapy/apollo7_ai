from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from app.core.database import get_db
from app.dependencies import get_project_for_user
from app.domain.production_bible import ProjectProductionBible, StyleBible
from app.models.orm import ProjectORM

router = APIRouter(prefix="/v1/projects/{project_id}/production-bible", tags=["production-bible"])


def _load_bible(project: ProjectORM) -> ProjectProductionBible:
    raw = (project.creative_preferences or {}).get("production_bible")
    if raw:
        return ProjectProductionBible.model_validate(raw)
    return ProjectProductionBible(project_id=project.id, style=StyleBible())


@router.get("")
async def get_production_bible(
    project: ProjectORM = Depends(get_project_for_user),
) -> ProjectProductionBible:
    return _load_bible(project)


@router.put("")
async def upsert_production_bible(
    data: ProjectProductionBible,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> ProjectProductionBible:
    payload = data.model_copy(update={"project_id": project.id})
    prefs = dict(project.creative_preferences or {})
    prefs["production_bible"] = payload.model_dump(mode="json")
    project.creative_preferences = prefs
    flag_modified(project, "creative_preferences")
    await session.flush()
    return payload
