"""Assemble CreateVideoJobRequest bodies from screenplay + locked cast."""

from __future__ import annotations

import re
import unicodedata
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.domain.screenplay import Screenplay
from app.models.orm import CharacterORM, ProjectORM
from app.services.screenplay_service import screenplay_service

# Scene durations must partition into Veo clips of 4 / 6 / 8 seconds.
DEFAULT_SCENE_DURATION_SECONDS = 6
FPS = 24

_VOICE_NOISE = re.compile(
    r"\b(voice|on phone|phone|offscreen|os|vo|narrator|interior|exterior)\b",
    re.IGNORECASE,
)
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def _normalize_speaker_key(name: str) -> str:
    lowered = unicodedata.normalize("NFKD", name.lower())
    lowered = "".join(ch for ch in lowered if not unicodedata.combining(ch))
    lowered = lowered.replace("'", "").replace("`", "").replace("’", "")
    lowered = _VOICE_NOISE.sub(" ", lowered)
    lowered = _NON_ALNUM.sub(" ", lowered)
    return " ".join(lowered.split())


def _resolve_to_locked_name(story_name: str, locked_names: list[str]) -> str:
    """Map screenplay speaker labels onto locked cast binding names."""
    if not locked_names:
        return story_name
    if len(locked_names) == 1:
        return locked_names[0]

    trimmed = story_name.strip()
    if not trimmed:
        return locked_names[0]

    for locked in locked_names:
        if locked.lower() == trimmed.lower():
            return locked

    key = _normalize_speaker_key(trimmed)
    if not key:
        return locked_names[0]

    for locked in locked_names:
        lk = _normalize_speaker_key(locked)
        if not lk:
            continue
        if key == lk or key.startswith(lk) or lk.startswith(key):
            return locked
        key_first = key.split(" ", 1)[0]
        locked_first = lk.split(" ", 1)[0]
        if key_first and locked_first and key_first == locked_first:
            return locked

    return locked_names[0]


class VideoJobAssembler:
    async def build_from_project(
        self,
        session: AsyncSession,
        project: ProjectORM,
    ) -> dict[str, Any]:
        characters = await self._locked_characters(session, project.id)
        if not characters:
            raise AppError(
                code="NO_CHARACTERS",
                message="Lock at least one character before starting a video job.",
                status_code=400,
            )

        try:
            screenplay_payload = await screenplay_service.get_latest(session, project.id)
        except AppError:
            raise AppError(
                code="SCREENPLAY_NOT_FOUND",
                message="Generate a screenplay before starting a video job.",
                status_code=400,
            ) from None

        screenplay = Screenplay.model_validate(screenplay_payload)
        if not screenplay.scenes:
            raise AppError(
                code="SCREENPLAY_EMPTY",
                message="Screenplay has no scenes.",
                status_code=400,
            )

        bindings: list[dict[str, str]] = []
        character_prompts: list[dict[str, str]] = []
        seen_jobs: set[str] = set()
        for character in characters:
            payload = character.payload or {}
            job_id = str(payload.get("job_id") or "").strip()
            name = str(payload.get("canonical_name") or "").strip()
            if not job_id or not name:
                raise AppError(
                    code="CHARACTER_INCOMPLETE",
                    message="Each locked character needs a name and character job_id.",
                    status_code=400,
                    details={"character_id": str(character.id)},
                )
            if job_id in seen_jobs:
                continue
            seen_jobs.add(job_id)
            char_key = f"char_{len(bindings) + 1}"
            bindings.append(
                {
                    "character_id": char_key,
                    "name": name,
                    "character_job_id": job_id,
                }
            )
            character_prompts.append({"character_id": char_key, "name": name})

        if not bindings:
            raise AppError(
                code="NO_CHARACTERS",
                message="Lock at least one character before starting a video job.",
                status_code=400,
            )

        locked_names = [b["name"] for b in bindings]
        known_names = set(locked_names)
        scene_prompts: list[dict[str, Any]] = []
        screenplay_scenes: list[dict[str, Any]] = []
        cursor = 0.0
        frame_cursor = 0

        for index, scene in enumerate(screenplay.scenes, start=1):
            duration = DEFAULT_SCENE_DURATION_SECONDS
            end = cursor + duration
            end_frame = frame_cursor + duration * FPS

            dialogue = [
                {
                    "id": line.id,
                    "character_name": _resolve_to_locked_name(
                        line.character_name, locked_names
                    ),
                    "text": line.text,
                }
                for line in scene.dialogue
            ]
            narration = [
                {"id": line.id, "text": line.text} for line in scene.narration
            ]

            present = sorted(
                {
                    _resolve_to_locked_name(line.character_name, locked_names)
                    for line in scene.dialogue
                    if line.character_name
                }
            )
            if not present:
                present = sorted(known_names)

            dialogue_excerpt = dialogue[0]["text"] if dialogue else ""
            narration_excerpt = narration[0]["text"] if narration else ""
            location = scene.location or "Unspecified location"
            purpose = scene.narrative_purpose or scene.title
            emotion = scene.emotional_arc or "neutral"

            scene_prompts.append(
                {
                    "scene_id": f"scene_{index}",
                    "sequence_number": index,
                    "title": scene.title,
                    "duration_seconds": duration,
                    "start_seconds": cursor,
                    "end_seconds": end,
                    "start_frame": frame_cursor,
                    "end_frame": end_frame,
                    "location": location,
                    "characters_present": present,
                    "dialogue_excerpt": dialogue_excerpt,
                    "narration_excerpt": narration_excerpt,
                    "emotional_beat": emotion,
                    "video_prompt": f"{purpose} at {location}.",
                    "negative_prompt": "No text overlays, no watermarks, no identity drift.",
                    "camera_angles": [
                        {
                            "shot_size": "medium",
                            "camera_angle": "eye_level",
                            "movement": "static",
                            "lens_mm": 35,
                        }
                    ],
                    "start_frame_description": f"Opening of {scene.title}: {purpose}",
                    "end_frame_description": f"Closing of {scene.title}.",
                }
            )
            screenplay_scenes.append(
                {
                    "title": scene.title,
                    "dialogue": dialogue,
                    "narration": narration,
                }
            )
            cursor = end
            frame_cursor = end_frame

        total_duration = cursor
        return {
            "project": {
                "project_id": str(project.id),
                "title": project.title or screenplay.title,
                "fps": FPS,
                "total_duration_seconds": total_duration,
                "total_frames": int(round(total_duration * FPS)),
                "character_prompts": character_prompts,
                "screenplay": {
                    "version": screenplay.version,
                    "title": screenplay.title,
                    "scenes": screenplay_scenes,
                },
                "scene_prompts": scene_prompts,
            },
            "character_bindings": bindings,
            "output": {"aspect_ratio": "16:9", "resolution": "1080p"},
        }

    async def _locked_characters(
        self, session: AsyncSession, project_id: UUID
    ) -> list[CharacterORM]:
        result = await session.execute(
            select(CharacterORM).where(
                CharacterORM.project_id == project_id,
                CharacterORM.deleted_at.is_(None),
                CharacterORM.approved.is_(True),
            )
        )
        return list(result.scalars().all())


video_job_assembler = VideoJobAssembler()
