from copy import deepcopy
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import get_current_user_id
from app.dependencies import get_project_for_user
from app.models.orm import CharacterORM, MediaAssetORM, ProjectORM, ScreenplayVersionORM
from app.schemas.requests import CharacterCastRequest, CharacterLockRequest
from app.services.character_persist_service import character_persist_service

router = APIRouter(prefix="/v1/projects/{project_id}/characters", tags=["characters"])


@router.post("/extract")
async def extract_characters(
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    screenplay_result = await session.execute(
        select(ScreenplayVersionORM)
        .where(ScreenplayVersionORM.project_id == project.id)
        .order_by(ScreenplayVersionORM.version.desc())
        .limit(1)
    )
    screenplay = screenplay_result.scalar_one_or_none()
    if screenplay is None:
        raise AppError(
            code="SCREENPLAY_NOT_FOUND",
            message="Generate a screenplay before extracting characters.",
            status_code=409,
        )

    payload = screenplay.payload or {}
    profile_by_name = {
        str(item.get("name") or "").strip().casefold(): item
        for item in ((payload.get("analysis") or {}).get("character_profiles") or [])
        if str(item.get("name") or "").strip()
    }
    dialogue_by_name: dict[str, list[dict]] = {}
    canonical_names: dict[str, str] = {}
    for scene in payload.get("scenes") or []:
        for line in scene.get("dialogue") or []:
            name = str(line.get("character_name") or "").strip()
            if not name:
                continue
            key = name.casefold()
            canonical_names.setdefault(key, name)
            dialogue_by_name.setdefault(key, []).append(line)

    for key, item in profile_by_name.items():
        canonical_names.setdefault(key, str(item["name"]).strip())
    if not canonical_names:
        raise AppError(
            code="NO_CHARACTERS_FOUND",
            message="The screenplay does not contain named speaking characters.",
            status_code=422,
        )

    existing_result = await session.execute(
        select(CharacterORM).where(
            CharacterORM.project_id == project.id,
            CharacterORM.deleted_at.is_(None),
        )
    )
    existing = {
        str((row.payload or {}).get("canonical_name") or "").casefold(): row
        for row in existing_result.scalars().all()
    }
    extracted: list[CharacterORM] = []
    for index, (key, name) in enumerate(canonical_names.items()):
        profile = profile_by_name.get(key) or {}
        lines = dialogue_by_name.get(key) or []
        speaking_style = str(profile.get("speaking_style") or "natural, grounded")
        character_payload = {
            "id": str(existing[key].id if key in existing else uuid4()),
            "project_id": str(project.id),
            "canonical_name": name,
            "role": "protagonist" if index == 0 else "supporting",
            "age_description": None,
            "personality_traits": list(profile.get("dominant_emotions") or []),
            "motivations": [],
            "relationships": [],
            "speaking_style": speaking_style,
            "cultural_context": None,
            "visual_identity": {
                "description": f"Production-ready visual identity for {name}.",
                "color_palette": [],
                "distinguishing_features": [],
                "immutable_traits": [],
                "prohibited_changes": [],
            },
            "voice_identity": {
                "description": speaking_style,
                "emotional_range": ", ".join(
                    list(profile.get("dominant_emotions") or [])
                )
                or None,
            },
            "continuity_rules": [f"Keep {name}'s identity consistent across scenes."],
            "prohibited_changes": [],
            "reference_asset_ids": [],
            "reference_image_urls": [],
            "version": screenplay.version,
            "dialogue_line_count": len(lines),
            "casting": {"status": "uncast"},
        }
        row = existing.get(key)
        if row is None:
            row = CharacterORM(
                id=UUID(character_payload["id"]),
                project_id=project.id,
                version=screenplay.version,
                payload=character_payload,
            )
            session.add(row)
        else:
            preserved_casting = (row.payload or {}).get("casting")
            preserved_assets = (row.payload or {}).get("reference_asset_ids")
            if preserved_casting:
                character_payload["casting"] = preserved_casting
            if preserved_assets:
                character_payload["reference_asset_ids"] = preserved_assets
            row.version = screenplay.version
            row.payload = character_payload
        extracted.append(row)

    await session.flush()
    return {
        "screenplay_version": screenplay.version,
        "characters": [row.payload for row in extracted],
    }


@router.post("/lock")
async def lock_character(
    data: CharacterLockRequest,
    project: ProjectORM = Depends(get_project_for_user),
    user_id: str = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_db),
) -> dict:
    job = await character_persist_service.ensure_job_for_lock(
        session,
        job_id=data.job_id,
        project_id=project.id,
        user_id=user_id,
    )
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
    if (
        not character
        or character.project_id != project.id
        or character.deleted_at is not None
    ):
        raise AppError(
            code="CHARACTER_NOT_FOUND", message="Character not found.", status_code=404
        )
    return character.payload


@router.post("/{character_id}/cast")
async def cast_character(
    character_id: UUID,
    data: CharacterCastRequest,
    project: ProjectORM = Depends(get_project_for_user),
    session: AsyncSession = Depends(get_db),
) -> dict:
    character = await session.get(CharacterORM, character_id)
    if (
        not character
        or character.project_id != project.id
        or character.deleted_at is not None
    ):
        raise AppError(
            code="CHARACTER_NOT_FOUND",
            message="Character not found.",
            status_code=404,
        )
    if data.visual_reference_asset_id is not None:
        media = await session.get(MediaAssetORM, data.visual_reference_asset_id)
        if not media or media.project_id != project.id:
            raise AppError(
                code="ASSET_NOT_FOUND",
                message="Visual reference asset not found.",
                status_code=404,
            )

    payload = deepcopy(character.payload or {})
    references = list(payload.get("reference_asset_ids") or [])
    if data.visual_reference_asset_id is not None:
        reference_id = str(data.visual_reference_asset_id)
        if reference_id not in references:
            references.append(reference_id)
    payload["reference_asset_ids"] = references
    payload["casting"] = {
        "status": "cast",
        "voice_profile_id": data.voice_profile_id,
        "visual_reference_asset_id": (
            str(data.visual_reference_asset_id)
            if data.visual_reference_asset_id
            else None
        ),
    }
    character.payload = payload
    character.approved = True
    await session.flush()
    return character.payload
