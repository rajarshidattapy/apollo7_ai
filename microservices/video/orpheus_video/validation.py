from __future__ import annotations

import math
from collections import Counter
from typing import Any

from .models import CharacterBinding, ValidationIssue

SUPPORTED_VEO_DURATIONS = (8, 6, 4)


def partition_duration(
    duration: float,
    supported_durations: tuple[int, ...] = SUPPORTED_VEO_DURATIONS,
) -> list[int] | None:
    """Return the fewest exact provider clips, preferring longer clips first."""
    if duration <= 0 or not math.isclose(duration, round(duration), abs_tol=1e-6):
        return None
    target = int(round(duration))

    def solve(remaining: int, current: list[int]) -> list[int] | None:
        if remaining == 0:
            return current
        for value in supported_durations:
            if value <= remaining:
                result = solve(remaining - value, [*current, value])
                if result is not None:
                    return result
        return None

    return solve(target, [])


def _duplicates(values: list[str]) -> set[str]:
    return {value for value, count in Counter(values).items() if count > 1}


def validate_project(
    project: dict[str, Any],
    bindings: list[CharacterBinding],
    *,
    supported_durations: tuple[int, ...] = SUPPORTED_VEO_DURATIONS,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []

    def error(code: str, path: str, message: str) -> None:
        issues.append(ValidationIssue(code=code, path=path, message=message))

    project_id = str(project.get("project_id") or "").strip()
    if not project_id:
        error("project_id_missing", "project.project_id", "project_id is required")
    title = str(project.get("title") or "").strip()
    if not title:
        error("project_title_missing", "project.title", "title is required")

    fps = project.get("fps")
    if not isinstance(fps, int) or fps <= 0:
        error("fps_invalid", "project.fps", "fps must be a positive integer")
        fps = 0
    total_duration = project.get("total_duration_seconds")
    if not isinstance(total_duration, (int, float)) or total_duration <= 0:
        error(
            "total_duration_invalid",
            "project.total_duration_seconds",
            "total_duration_seconds must be positive",
        )
        total_duration = 0
    total_frames = project.get("total_frames")
    if fps and total_duration and (
        not isinstance(total_frames, int)
        or total_frames != round(float(total_duration) * fps)
    ):
        error(
            "total_frames_mismatch",
            "project.total_frames",
            "total_frames must equal total_duration_seconds multiplied by fps",
        )

    binding_ids = [binding.character_id for binding in bindings]
    binding_names = [binding.name for binding in bindings]
    binding_jobs = [binding.character_job_id for binding in bindings]
    for value, path, code in (
        (binding_ids, "character_bindings.character_id", "duplicate_character_id"),
        (binding_names, "character_bindings.name", "duplicate_character_name"),
        (
            binding_jobs,
            "character_bindings.character_job_id",
            "duplicate_character_job",
        ),
    ):
        duplicates = sorted(_duplicates(value))
        if duplicates:
            error(code, path, f"Duplicate values: {', '.join(duplicates)}")

    prompt_characters = project.get("character_prompts") or []
    if not isinstance(prompt_characters, list):
        error(
            "character_prompts_invalid",
            "project.character_prompts",
            "character_prompts must be a list",
        )
        prompt_characters = []
    prompt_ids = [
        str(item.get("character_id") or "")
        for item in prompt_characters
        if isinstance(item, dict)
    ]
    prompt_names = [
        str(item.get("name") or "")
        for item in prompt_characters
        if isinstance(item, dict)
    ]
    if duplicates := sorted(_duplicates(prompt_ids)):
        error(
            "duplicate_project_character_id",
            "project.character_prompts.character_id",
            f"Duplicate character IDs: {', '.join(duplicates)}",
        )
    if duplicates := sorted(_duplicates(prompt_names)):
        error(
            "duplicate_project_character_name",
            "project.character_prompts.name",
            f"Duplicate character names: {', '.join(duplicates)}",
        )
    prompt_by_id = {
        str(item.get("character_id")): str(item.get("name"))
        for item in prompt_characters
        if isinstance(item, dict)
    }
    binding_by_id = {binding.character_id: binding for binding in bindings}
    for character_id, name in prompt_by_id.items():
        binding = binding_by_id.get(character_id)
        if binding is None:
            error(
                "character_binding_missing",
                f"character_bindings.{character_id}",
                f"No character-service binding was supplied for {name}",
            )
        elif binding.name != name:
            error(
                "character_name_mismatch",
                f"character_bindings.{character_id}.name",
                f"Expected {name!r}, received {binding.name!r}",
            )

    scenes = project.get("scene_prompts") or []
    if not isinstance(scenes, list) or not scenes:
        error(
            "scene_prompts_missing",
            "project.scene_prompts",
            "At least one scene prompt is required",
        )
        return issues
    scene_ids = [
        str(scene.get("scene_id") or "")
        for scene in scenes
        if isinstance(scene, dict)
    ]
    duplicates = sorted(_duplicates(scene_ids))
    if duplicates:
        error(
            "duplicate_scene_id",
            "project.scene_prompts.scene_id",
            f"Duplicate scene IDs: {', '.join(duplicates)}",
        )

    expected_start = 0.0
    expected_start_frame = 0
    known_names = set(binding_names)
    for index, scene in enumerate(scenes):
        path = f"project.scene_prompts[{index}]"
        if not isinstance(scene, dict):
            error("scene_invalid", path, "Each scene must be an object")
            continue
        sequence = scene.get("sequence_number")
        if sequence != index + 1:
            error(
                "scene_sequence_invalid",
                f"{path}.sequence_number",
                f"Expected sequence_number {index + 1}",
            )
        duration = scene.get("duration_seconds")
        if not isinstance(duration, (int, float)) or duration <= 0:
            error(
                "scene_duration_invalid",
                f"{path}.duration_seconds",
                "Scene duration must be positive",
            )
            continue
        if (
            partition_duration(
                float(duration),
                supported_durations,
            )
            is None
        ):
            error(
                "unsupported_scene_duration",
                f"{path}.duration_seconds",
                "Duration must be exactly partitionable into 4, 6, or 8 seconds",
            )
        start = scene.get("start_seconds")
        end = scene.get("end_seconds")
        if not isinstance(start, (int, float)) or not math.isclose(
            float(start), expected_start, abs_tol=1e-6
        ):
            error(
                "scene_timeline_gap",
                f"{path}.start_seconds",
                f"Expected start_seconds {expected_start:g}",
            )
        if not isinstance(end, (int, float)) or not math.isclose(
            float(end), expected_start + float(duration), abs_tol=1e-6
        ):
            error(
                "scene_end_mismatch",
                f"{path}.end_seconds",
                "end_seconds must equal start_seconds plus duration_seconds",
            )
        if fps:
            start_frame = scene.get("start_frame")
            end_frame = scene.get("end_frame")
            if start_frame != expected_start_frame:
                error(
                    "scene_start_frame_mismatch",
                    f"{path}.start_frame",
                    f"Expected start_frame {expected_start_frame}",
                )
            expected_end_frame = expected_start_frame + round(float(duration) * fps)
            if end_frame != expected_end_frame:
                error(
                    "scene_end_frame_mismatch",
                    f"{path}.end_frame",
                    f"Expected end_frame {expected_end_frame}",
                )
            expected_start_frame = expected_end_frame
        for name in scene.get("characters_present") or []:
            if name not in known_names:
                error(
                    "scene_character_unbound",
                    f"{path}.characters_present",
                    f"Character {name!r} has no binding",
                )
        expected_start += float(duration)

    if total_duration and not math.isclose(
        expected_start, float(total_duration), abs_tol=1e-6
    ):
        error(
            "scene_duration_total_mismatch",
            "project.scene_prompts",
            "Scene durations do not add up to total_duration_seconds",
        )

    screenplay_scenes = ((project.get("screenplay") or {}).get("scenes") or [])
    dialogue_ids: list[str] = []
    for scene_index, scene in enumerate(screenplay_scenes):
        if not isinstance(scene, dict):
            continue
        for line_index, dialogue in enumerate(scene.get("dialogue") or []):
            if isinstance(dialogue, dict):
                line_id = str(dialogue.get("id") or "")
                dialogue_ids.append(line_id)
                if not line_id:
                    error(
                        "screenplay_line_id_missing",
                        (
                            f"project.screenplay.scenes[{scene_index}]"
                            f".dialogue[{line_index}].id"
                        ),
                        "Every dialogue line requires an ID",
                    )
                speaker = str(dialogue.get("character_name") or "")
                if speaker and speaker not in known_names:
                    error(
                        "dialogue_character_unbound",
                        (
                            f"project.screenplay.scenes[{scene_index}]"
                            f".dialogue[{line_index}].character_name"
                        ),
                        f"Dialogue speaker {speaker!r} has no binding",
                    )
        for line_index, narration in enumerate(scene.get("narration") or []):
            if isinstance(narration, dict):
                line_id = str(narration.get("id") or "")
                dialogue_ids.append(line_id)
                if not line_id:
                    error(
                        "screenplay_line_id_missing",
                        (
                            f"project.screenplay.scenes[{scene_index}]"
                            f".narration[{line_index}].id"
                        ),
                        "Every narration line requires an ID",
                    )
    duplicate_dialogue = sorted(_duplicates(dialogue_ids))
    if duplicate_dialogue:
        error(
            "duplicate_screenplay_line_id",
            "project.screenplay.scenes",
            f"Duplicate dialogue/narration IDs: {', '.join(duplicate_dialogue)}",
        )
    return issues
