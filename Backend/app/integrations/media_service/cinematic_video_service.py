from __future__ import annotations

import math
from typing import Any
from uuid import UUID

import httpx
from pydantic import BaseModel, Field

from app.config import Settings, settings
from app.domain.production import (
    CharacterSpec,
    CinematicScript,
    LocationSpec,
    PropSpec,
    ShotSpec,
    VisualBible,
)

PROVIDER_DURATIONS = {
    "sora_2_pro": (20, 16, 12, 8, 4),
    "veo_3_1": (8, 6, 4),
}


def partition_provider_duration(
    duration_seconds: int,
    *,
    provider_id: str = "sora_2_pro",
) -> list[int] | None:
    """Return the fewest exact provider clips, preferring longer clips."""

    if duration_seconds <= 0:
        return None
    supported = PROVIDER_DURATIONS.get(provider_id)
    if supported is None:
        raise ValueError(f"Unsupported cinematic video provider: {provider_id}")
    best: list[int] | None = None

    def visit(remaining: int, values: list[int]) -> None:
        nonlocal best
        if remaining == 0:
            if best is None or len(values) < len(best):
                best = values
            return
        if best is not None and len(values) >= len(best):
            return
        for candidate in supported:
            if candidate <= remaining:
                visit(remaining - candidate, [*values, candidate])

    visit(duration_seconds, [])
    return best


def partition_veo_duration(duration_seconds: int) -> list[int] | None:
    """Compatibility helper for callers that still need the Veo profile."""

    return partition_provider_duration(
        duration_seconds,
        provider_id="veo_3_1",
    )


def provider_duration(
    target_seconds: float,
    *,
    provider_id: str = "veo_3_1",
) -> int:
    """Find the shortest supported generation duration that covers the edit."""

    candidate = max(4, math.ceil(target_seconds))
    while (
        partition_provider_duration(candidate, provider_id=provider_id) is None
    ):
        candidate += 1
    return candidate


class ProviderTrim(BaseModel):
    shot_id: str
    target_duration_seconds: float
    generated_duration_seconds: int
    provider_segments: list[int]
    trim_tail_seconds: float = Field(ge=0)


class VideoServicePackage(BaseModel):
    provider_id: str
    ready: bool
    blockers: list[str] = Field(default_factory=list)
    request: dict[str, Any]
    trim_plan: list[ProviderTrim]
    target_duration_seconds: float
    generation_duration_seconds: int


class CinematicVideoServiceCompiler:
    def __init__(self, runtime: Settings = settings):
        self.settings = runtime

    def compile(
        self,
        *,
        project_id: UUID,
        title: str,
        script: CinematicScript,
        characters: list[CharacterSpec],
        visual_bible: VisualBible,
        shots: list[ShotSpec],
        locations: list[LocationSpec] | None = None,
        location: LocationSpec | None = None,
        props: list[PropSpec] | None = None,
        reference_assets: list[dict[str, Any]] | None = None,
    ) -> VideoServicePackage:
        ordered_shots = sorted(shots, key=lambda item: item.sequence)
        normalized_locations = list(locations or ([location] if location else []))
        normalized_props = list(props or [])
        character_by_id = {item.entity_id: item for item in characters}
        location_by_id = {
            item.entity_id: item for item in normalized_locations
        }
        prop_by_id = {item.entity_id: item for item in normalized_props}
        reference_ids = {
            str(item.get("entity_id"))
            for item in (reference_assets or [])
            if item.get("entity_id")
        }
        provider_id = self.settings.cinematic_video_provider
        trim_plan = [
            ProviderTrim(
                shot_id=shot.entity_id,
                target_duration_seconds=shot.duration_seconds,
                generated_duration_seconds=provider_duration(
                    shot.duration_seconds,
                    provider_id=provider_id,
                ),
                provider_segments=partition_provider_duration(
                    provider_duration(
                        shot.duration_seconds,
                        provider_id=provider_id,
                    ),
                    provider_id=provider_id,
                )
                or [],
                trim_tail_seconds=round(
                    provider_duration(
                        shot.duration_seconds,
                        provider_id=provider_id,
                    )
                    - shot.duration_seconds,
                    3,
                ),
            )
            for shot in ordered_shots
        ]
        trim_by_shot = {item.shot_id: item for item in trim_plan}

        blockers: list[str] = []
        bindings: list[dict[str, str]] = []
        for character in characters:
            if not character.provider_job_id:
                blockers.append(
                    f"{character.name} needs an approved character-service job."
                )
                continue
            bindings.append(
                {
                    "character_id": character.entity_id,
                    "name": character.name,
                    "character_job_id": character.provider_job_id,
                }
            )
        if not normalized_locations:
            blockers.append("At least one approved location is required.")

        start_seconds = 0
        scene_prompts: list[dict[str, Any]] = []
        screenplay_scenes: list[dict[str, Any]] = []
        beat_by_sequence = {beat.sequence: beat for beat in script.beats}
        negative_style = ", ".join(visual_bible.negative_style_rules)

        for shot in ordered_shots:
            generation = trim_by_shot[shot.entity_id].generated_duration_seconds
            end_seconds = start_seconds + generation
            characters_present = [
                character_by_id[item].name
                for item in shot.character_ids
                if item in character_by_id
            ]
            selected_location = location_by_id.get(shot.location_id)
            if selected_location is None:
                blockers.append(
                    f"{shot.entity_id} references unknown location {shot.location_id}."
                )
                selected_location = normalized_locations[0]
            unknown_props = [
                entity_id
                for entity_id in shot.prop_ids
                if entity_id not in prop_by_id
            ]
            if unknown_props:
                blockers.append(
                    f"{shot.entity_id} references unknown props: "
                    f"{', '.join(unknown_props)}."
                )
            shot_reference_ids = [
                entity_id
                for entity_id in [shot.location_id, *shot.prop_ids]
                if entity_id in reference_ids
            ]
            beat = beat_by_sequence.get(shot.scene_beat_sequence)
            dialogue = " ".join(
                item.get("text", "")
                for item in (beat.dialogue if beat else [])
                if item.get("text")
            )
            narration = beat.narration if beat and beat.narration else ""
            scene_prompts.append(
                {
                    "scene_id": shot.entity_id,
                    "sequence_number": shot.sequence,
                    "title": shot.title,
                    "duration_seconds": generation,
                    "start_seconds": start_seconds,
                    "end_seconds": end_seconds,
                    "start_frame": start_seconds * 24,
                    "end_frame": end_seconds * 24,
                    "location": selected_location.name,
                    "location_id": selected_location.entity_id,
                    "prop_ids": [
                        item for item in shot.prop_ids if item in prop_by_id
                    ],
                    "reference_asset_ids": shot_reference_ids,
                    "characters_present": characters_present,
                    "dialogue_excerpt": dialogue,
                    "narration_excerpt": narration,
                    "emotional_beat": (
                        beat.emotional_state if beat else shot.story_function
                    ),
                    "video_prompt": shot.prompt,
                    "negative_prompt": ", ".join(
                        [*shot.must_not, negative_style]
                    ).strip(", "),
                    "camera_angles": [
                        {
                            "shot_size": shot.shot_size,
                            "camera_angle": shot.camera_angle,
                            "movement": shot.camera_movement,
                            "lens_mm": shot.lens_mm,
                        }
                    ],
                    "start_frame_description": (
                        f"{shot.action_beats[0].action} "
                        f"Continuity entering: {'; '.join(shot.continuity_in)}"
                    ),
                    "end_frame_description": (
                        f"{shot.action_beats[-1].action} "
                        f"Continuity leaving: {'; '.join(shot.continuity_out)}"
                    ),
                    "editorial_target_duration_seconds": shot.duration_seconds,
                }
            )
            screenplay_scenes.append(
                {
                    "title": shot.title,
                    "dialogue": beat.dialogue if beat else [],
                    "narration": (
                        [{"id": f"narration_{shot.sequence}", "text": narration}]
                        if narration
                        else []
                    ),
                }
            )
            start_seconds = end_seconds

        request = {
            "project": {
                "project_id": str(project_id),
                "title": title,
                "video_provider_profile": provider_id,
                "fps": 24,
                "total_duration_seconds": start_seconds,
                "total_frames": start_seconds * 24,
                "editorial_target_duration_seconds": (script.total_duration_seconds),
                "character_prompts": [
                    {
                        "character_id": item.entity_id,
                        "name": item.name,
                        "identity_description": item.identity_description,
                        "immutable_traits": item.immutable_traits,
                        "wardrobe_states": item.wardrobe_states,
                    }
                    for item in characters
                ],
                "visual_bible": visual_bible.model_dump(mode="json"),
                "location_bible": [
                    item.model_dump(mode="json")
                    for item in normalized_locations
                ],
                "prop_bible": [
                    item.model_dump(mode="json") for item in normalized_props
                ],
                "reference_assets": reference_assets or [],
                "screenplay": {
                    "version": 1,
                    "title": script.title,
                    "scenes": screenplay_scenes,
                },
                "scene_prompts": scene_prompts,
            },
            "character_bindings": bindings,
            "output": {"aspect_ratio": "16:9", "resolution": "1080p"},
        }
        return VideoServicePackage(
            provider_id=provider_id,
            ready=not blockers,
            blockers=blockers,
            request=request,
            trim_plan=trim_plan,
            target_duration_seconds=script.total_duration_seconds,
            generation_duration_seconds=start_seconds,
        )


class CinematicVideoServiceClient:
    def __init__(
        self,
        runtime: Settings = settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.settings = runtime
        self.transport = transport

    def _headers(self, *, idempotency_key: str | None = None) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.settings.media_service_token:
            headers["Authorization"] = f"Bearer {self.settings.media_service_token}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    async def create_job(
        self,
        package: VideoServicePackage,
        *,
        idempotency_key: str,
    ) -> dict[str, Any]:
        if not package.ready:
            raise ValueError("; ".join(package.blockers))
        async with httpx.AsyncClient(
            base_url=self.settings.media_service_base_url,
            timeout=self.settings.media_job_timeout_seconds,
            transport=self.transport,
        ) as client:
            response = await client.post(
                "/v1/video-jobs",
                json=package.request,
                headers=self._headers(idempotency_key=idempotency_key),
            )
            response.raise_for_status()
            return response.json()

    async def status(self, job_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(
            base_url=self.settings.media_service_base_url,
            timeout=60,
            transport=self.transport,
        ) as client:
            response = await client.get(
                f"/v1/video-jobs/{job_id}",
                headers=self._headers(),
            )
            response.raise_for_status()
            return response.json()

    async def approve_scene(
        self,
        *,
        job_id: str,
        scene_id: str,
        scene_version: int,
        assets: list[dict[str, Any]],
        actor_id: str,
        idempotency_key: str,
        audio_version: int | None = None,
    ) -> dict[str, Any]:
        headers = self._headers(idempotency_key=idempotency_key)
        headers["X-Orpheus-Actor-Id"] = actor_id
        async with httpx.AsyncClient(
            base_url=self.settings.media_service_base_url,
            timeout=60,
            transport=self.transport,
        ) as client:
            response = await client.post(
                f"/v1/video-jobs/{job_id}/scenes/{scene_id}/approve",
                json={
                    "scene_version": scene_version,
                    "assets": assets,
                    "audio_version": audio_version,
                },
                headers=headers,
            )
            response.raise_for_status()
            return response.json()

    async def revise_scene_asset(
        self,
        *,
        job_id: str,
        scene_id: str,
        asset_id: str,
        instruction: str,
        expected_scene_version: int,
        expected_asset_version: int,
        idempotency_key: str,
        reference_image: tuple[bytes, str] | None = None,
    ) -> dict[str, Any]:
        files = None
        if reference_image is not None:
            files = {
                "reference_image": (
                    "revision-reference.png",
                    reference_image[0],
                    reference_image[1],
                )
            }
        async with httpx.AsyncClient(
            base_url=self.settings.media_service_base_url,
            timeout=self.settings.media_job_timeout_seconds,
            transport=self.transport,
        ) as client:
            response = await client.post(
                (
                    f"/v1/video-jobs/{job_id}/scenes/{scene_id}/assets/"
                    f"{asset_id}/revisions"
                ),
                data={
                    "instruction": instruction,
                    "expected_scene_version": expected_scene_version,
                    "expected_asset_version": expected_asset_version,
                },
                files=files,
                headers=self._headers(idempotency_key=idempotency_key),
            )
            response.raise_for_status()
            return response.json()

    async def attach_scene_audio(
        self,
        *,
        job_id: str,
        scene_id: str,
        audio: bytes,
        mime_type: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(
            base_url=self.settings.media_service_base_url,
            timeout=self.settings.media_job_timeout_seconds,
            transport=self.transport,
        ) as client:
            response = await client.post(
                f"/v1/video-jobs/{job_id}/scenes/{scene_id}/audio",
                files={"audio": ("scene.wav", audio, mime_type)},
                headers=self._headers(idempotency_key=idempotency_key),
            )
            response.raise_for_status()
            return response.json()

    async def retry_scene_video(
        self,
        *,
        job_id: str,
        scene_id: str,
        instruction: str | None,
        idempotency_key: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(
            base_url=self.settings.media_service_base_url,
            timeout=60,
            transport=self.transport,
        ) as client:
            response = await client.post(
                f"/v1/video-jobs/{job_id}/scenes/{scene_id}/video/retry",
                json={"instruction": instruction},
                headers=self._headers(idempotency_key=idempotency_key),
            )
            response.raise_for_status()
            return response.json()

    async def resume(
        self,
        *,
        job_id: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(
            base_url=self.settings.media_service_base_url,
            timeout=60,
            transport=self.transport,
        ) as client:
            response = await client.post(
                f"/v1/video-jobs/{job_id}/resume",
                headers=self._headers(idempotency_key=idempotency_key),
            )
            response.raise_for_status()
            return response.json()

    async def asset(
        self,
        *,
        job_id: str,
        asset_id: str,
        version: int | None = None,
    ) -> tuple[bytes, str]:
        params = {"version": version} if version else None
        async with httpx.AsyncClient(
            base_url=self.settings.media_service_base_url,
            timeout=self.settings.media_job_timeout_seconds,
            transport=self.transport,
        ) as client:
            response = await client.get(
                f"/v1/video-jobs/{job_id}/assets/{asset_id}",
                params=params,
                headers=self._headers(),
            )
            response.raise_for_status()
            return (
                response.content,
                response.headers.get("content-type", "application/octet-stream"),
            )


cinematic_video_service_compiler = CinematicVideoServiceCompiler()
cinematic_video_service_client = CinematicVideoServiceClient()
