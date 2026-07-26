from __future__ import annotations

from typing import Any

from .models import (
    CameraPlan,
    LocationBibleEntry,
    NormalizedProjectPlan,
    NormalizedScenePlan,
    ProvenanceValue,
    ShotPlan,
    VisualBible,
)
from .validation import partition_duration


def _value(value: Any, provenance: str = "source") -> ProvenanceValue:
    return ProvenanceValue(value=value, provenance=provenance)


def build_base_plan(
    project: dict[str, Any],
    *,
    supported_durations: tuple[int, ...] = (8, 6, 4),
) -> NormalizedProjectPlan:
    """Create the invariant skeleton that an LLM may enrich but not rewrite."""
    scenes: list[NormalizedScenePlan] = []
    locations: dict[str, LocationBibleEntry] = {}
    source_locations = {
        str(item.get("name") or ""): item
        for item in project.get("location_bible") or []
        if isinstance(item, dict) and item.get("name")
    }
    screenplay_scenes = list(
        (project.get("screenplay") or {}).get("scenes") or []
    )
    for scene_index, scene in enumerate(project["scene_prompts"]):
        scene_id = str(scene["scene_id"])
        screenplay_scene = (
            screenplay_scenes[scene_index]
            if scene_index < len(screenplay_scenes)
            and isinstance(screenplay_scenes[scene_index], dict)
            else {}
        )
        dialogue = "\n".join(
            str(line.get("text") or "").strip()
            for line in screenplay_scene.get("dialogue") or []
            if isinstance(line, dict) and str(line.get("text") or "").strip()
        ) or str(scene.get("dialogue_excerpt") or "")
        narration = "\n".join(
            str(line.get("text") or "").strip()
            for line in screenplay_scene.get("narration") or []
            if isinstance(line, dict) and str(line.get("text") or "").strip()
        ) or str(scene.get("narration_excerpt") or "")
        duration_parts = partition_duration(
            float(scene["duration_seconds"]),
            supported_durations,
        )
        if not duration_parts:
            raise ValueError(f"Unsupported duration for {scene_id}")
        location = str(scene.get("location") or "Unspecified location")
        source_location = source_locations.get(location, {})
        locations.setdefault(
            location,
            LocationBibleEntry(
                location=location,
                description=_value(
                    str(source_location.get("geography") or location),
                    "source",
                ),
                lighting=_value(
                    list(source_location.get("lighting_states") or [])
                    or "cinematically motivated natural light",
                    "source" if source_location else "default",
                ),
                weather=_value(
                    "preserve screenplay weather continuity", "default"
                ),
                immutable_details=_value(
                    [
                        *list(source_location.get("landmarks") or []),
                        *list(source_location.get("prohibited_drift") or []),
                    ],
                    "source" if source_location else "default",
                ),
            ),
        )
        camera_angles = [
            angle
            for angle in scene.get("camera_angles") or []
            if isinstance(angle, dict)
        ]
        shot_start = float(scene["start_seconds"])
        shots: list[ShotPlan] = []
        for index, duration in enumerate(duration_parts):
            angle = (
                camera_angles[min(index, len(camera_angles) - 1)]
                if camera_angles
                else {}
            )
            shot_id = f"{scene_id}_shot_{index + 1}"
            prompt_parts = [
                str(scene.get("video_prompt") or "").strip(),
                str(angle.get("prompt_fragment") or "").strip(),
                str(angle.get("composition_notes") or "").strip(),
            ]
            prompt = " ".join(part for part in prompt_parts if part)
            if not prompt:
                prompt = (
                    f"Cinematic scene at {location}. "
                    f"{scene.get('emotional_beat') or ''}"
                ).strip()
            start_description = (
                str(scene.get("start_frame_description") or "").strip()
                if index == 0
                else (
                    "Continue the prior action without a jump in identity, "
                    "wardrobe, props, lighting, or screen direction."
                )
            )
            end_description = (
                str(scene.get("end_frame_description") or "").strip()
                if index == len(duration_parts) - 1
                else (
                    f"A natural intermediate boundary after {duration} seconds "
                    f"that can begin the next shot without a continuity jump."
                )
            )
            shots.append(
                ShotPlan(
                    shot_id=shot_id,
                    sequence_number=index + 1,
                    duration_seconds=duration,
                    start_seconds=shot_start,
                    end_seconds=shot_start + duration,
                    characters_present=list(scene.get("characters_present") or []),
                    source_facts=str(scene.get("video_prompt") or ""),
                    source_negative_constraints=str(
                        scene.get("negative_prompt") or ""
                    ),
                    prompt=prompt,
                    negative_prompt=str(scene.get("negative_prompt") or ""),
                    camera=CameraPlan(
                        shot_size=str(angle.get("shot_size", "medium")),
                        camera_angle=str(
                            angle.get("camera_angle", "eye_level")
                        ),
                        movement=str(angle.get("movement", "static")),
                        lens_mm=int(angle.get("lens_mm", 50)),
                        composition_notes=str(
                            angle.get("composition_notes", "")
                        ),
                        blocking=str(angle.get("blocking", "")),
                        observable_action=str(
                            angle.get("observable_action", prompt)
                        ),
                    ),
                    start_frame_description=start_description,
                    end_frame_description=end_description,
                    requires_end_frame=True,
                    continuity=(
                        "continuous"
                        if index < len(duration_parts) - 1
                        else "transition"
                    ),
                    sound_intent=(
                        "\n".join(
                            value for value in (dialogue, narration) if value
                        )
                    ),
                )
            )
            shot_start += duration
        scenes.append(
            NormalizedScenePlan(
                scene_id=scene_id,
                sequence_number=int(scene["sequence_number"]),
                title=str(scene.get("title") or scene_id),
                duration_seconds=float(scene["duration_seconds"]),
                editorial_target_duration_seconds=float(
                    scene.get("editorial_target_duration_seconds")
                    or scene["duration_seconds"]
                ),
                location=location,
                dialogue=dialogue,
                narration=narration,
                emotional_beat=str(scene.get("emotional_beat") or ""),
                shots=shots,
            )
        )
    return NormalizedProjectPlan(
        project_id=str(project["project_id"]),
        title=str(project["title"]),
        fps=int(project["fps"]),
        total_duration_seconds=float(project["total_duration_seconds"]),
        visual_bible=VisualBible(
            style=_value(
                "cinematic photorealism with restrained color grading", "default"
            ),
            aspect_ratio=_value("16:9", "default"),
            color_palette=_value(
                "naturalistic, location-motivated palette", "default"
            ),
            lighting_policy=_value(
                "physically motivated light with consistent direction", "default"
            ),
            weather_policy=_value(
                "preserve screenplay weather continuity", "default"
            ),
            wardrobe_policy=_value(
                "lock wardrobe per character and story time", "default"
            ),
            identity_policy=_value(
                "character service angle grids are authoritative", "default"
            ),
            continuity_policy=_value(
                "preserve identity, wardrobe, props, geography, light, and weather",
                "default",
            ),
        ),
        location_bible=list(locations.values()),
        scenes=scenes,
    )


def invariant_projection(plan: NormalizedProjectPlan) -> dict[str, Any]:
    return {
        "project_id": plan.project_id,
        "title": plan.title,
        "fps": plan.fps,
        "total_duration_seconds": plan.total_duration_seconds,
        "scenes": [
            {
                "scene_id": scene.scene_id,
                "sequence_number": scene.sequence_number,
                "title": scene.title,
                "duration_seconds": scene.duration_seconds,
                "editorial_target_duration_seconds": (
                    scene.editorial_target_duration_seconds
                ),
                "location": scene.location,
                "dialogue": scene.dialogue,
                "narration": scene.narration,
                "emotional_beat": scene.emotional_beat,
                "shots": [
                    {
                        "shot_id": shot.shot_id,
                        "sequence_number": shot.sequence_number,
                        "duration_seconds": shot.duration_seconds,
                        "start_seconds": shot.start_seconds,
                        "end_seconds": shot.end_seconds,
                        "characters_present": shot.characters_present,
                        "source_facts": shot.source_facts,
                        "source_negative_constraints": (
                            shot.source_negative_constraints
                        ),
                    }
                    for shot in scene.shots
                ],
            }
            for scene in plan.scenes
        ],
    }


def accept_enrichment(
    base: NormalizedProjectPlan,
    candidate: dict[str, Any] | NormalizedProjectPlan,
) -> NormalizedProjectPlan:
    normalized = (
        candidate
        if isinstance(candidate, NormalizedProjectPlan)
        else NormalizedProjectPlan.model_validate(candidate)
    )
    if invariant_projection(base) != invariant_projection(normalized):
        raise ValueError("LLM enrichment changed locked screenplay invariants")
    return normalized


def enrichment_prompt(
    project: dict[str, Any],
    base: NormalizedProjectPlan,
) -> str:
    import json

    return (
        "You are the continuity planner for a production video pipeline. "
        "Return a NormalizedProjectPlan JSON object matching the supplied schema. "
        "Enrich only visual_bible, location_bible, shot prompt, negative_prompt, "
        "camera, frame descriptions, continuity, and sound_intent. Never change "
        "project IDs, title, FPS, durations, scene order, shot IDs, character names, "
        "dialogue, narration, story facts, or timing. Mark new values with "
        "provenance='llm'; retain source/default provenance where unchanged.\n\n"
        f"SOURCE PROJECT:\n{json.dumps(project, ensure_ascii=False)}\n\n"
        f"LOCKED BASE PLAN:\n{base.model_dump_json()}"
    )


def image_prompt(
    *,
    plan: NormalizedProjectPlan,
    scene: NormalizedScenePlan,
    shot: ShotPlan,
    boundary: str,
    instruction: str | None = None,
) -> str:
    description = (
        shot.start_frame_description
        if boundary == "start"
        else shot.end_frame_description
    )
    additions = f"\nRequested revision: {instruction}" if instruction else ""
    location_bible = next(
        (
            item
            for item in plan.location_bible
            if item.location == scene.location
        ),
        None,
    )
    return f"""
Create one production-ready {boundary} frame for a cinematic 16:9 video shot.

PROJECT STYLE
{plan.visual_bible}

LOCATION
{scene.location}: {location_bible or ""}

CHARACTERS
Only these named characters may appear: {", ".join(shot.characters_present) or "none"}.
The labeled character angle-grid references are the immutable identity authority.
Preserve facial identity, age, body proportions, hair, wardrobe, and distinguishing
features. Do not blend identities or invent extra people.

SHOT
Immutable source facts: {shot.source_facts}
{shot.prompt}
Camera: {shot.camera}
Emotional beat: {scene.emotional_beat}
Boundary description: {description}

CONTINUITY
Match all supplied reference frames for weather, light direction, geography, props,
wardrobe, screen direction, and color grade. Compose a natural video boundary, not
a poster or collage. No text, captions, logos, grids, duplicate people, or split
panels. Negative constraints: {shot.negative_prompt}
Immutable source negative constraints: {shot.source_negative_constraints}
{additions}
""".strip()


def video_prompt(
    *,
    plan: NormalizedProjectPlan,
    scene: NormalizedScenePlan,
    shot: ShotPlan,
    correction: str | None = None,
) -> str:
    correction_text = (
        f"\nCRITIC CORRECTIONS\n{correction.strip()}" if correction else ""
    )
    return f"""
Generate one continuous {shot.duration_seconds}-second cinematic shot.
Start exactly from the supplied first frame and, when supplied, arrive naturally
at the supplied last frame. Preserve every character's face, body, hair, age,
wardrobe, and accessories. Preserve location geometry, props, weather, lighting,
screen direction, and color grade.

Immutable source facts: {shot.source_facts}
Action: {shot.prompt}
Camera: {shot.camera}
Emotion: {scene.emotional_beat}
Dialogue / sound intent: {shot.sound_intent}

Use physically plausible motion and stable anatomy. Do not introduce new people,
cuts, captions, logos, morphing, identity swaps, wardrobe changes, duplicated
limbs, or camera behavior not requested. {shot.source_negative_constraints}
{shot.negative_prompt}
{correction_text}
""".strip()
