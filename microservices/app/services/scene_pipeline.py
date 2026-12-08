from __future__ import annotations

import json
import math
from collections.abc import Iterable

from app.video_models import (
    CharacterBlocking,
    CharacterDefinition,
    CompiledScene,
    CompiledSequence,
    CompiledShot,
    CompileSceneRequest,
    CompileSequenceRequest,
    ContinuitySnapshot,
    LocationDefinition,
    MediaAsset,
    PlanningPromptRequest,
    PlanningPromptResponse,
    ProjectBible,
    SceneSpec,
    ShotSpec,
)

PLANNER_SYSTEM_PROMPT = """
You are a film director and continuity supervisor preparing short generative-video
shots. Convert one screenplay scene into a production-ready SceneSpec JSON object.

Rules:
1. Preserve every exact dialogue line and speaker. Never paraphrase final dialogue.
2. Split the scene into simple, independently generatable, single continuous shots.
   Each shot has one primary action, one camera move at most, and no hidden cuts.
3. Prefer 4, 6, or 8 second shots when Veo may be used. Never put more speech or
   action into a shot than can naturally occur in its duration.
4. Use stable character_id and location_id values from the project bible. Do not
   invent visual traits that conflict with canonical definitions.
5. Explicitly block every visible character: wardrobe, screen position, body
   orientation, gaze, pose, expression, held props, and visible condition.
6. Treat continuity as state, not prose. continuity_out of shot N must exactly
   equal continuity_in of shot N+1 for facts that do not change at the cut.
7. Plan locally accurate timed beats first, then verify the complete scene's
   narrative and emotional flow. Use the supplied audio cue times when present.
8. Establish screen direction and preserve the 180-degree rule unless the scene
   intentionally motivates a crossing.
9. Use reaction shots or over-the-shoulder shots for multi-character dialogue.
   Avoid asking one short model generation to stage several complex actions.
10. A start frame describes the exact state at time 0. An end frame describes the
    desired final state, not another scene. Do not rely on an end frame unless its
    composition can plausibly be reached in one continuous shot.
11. Narration is not automatically visible dialogue. Translate narration into
    observable action and environment only when supported by the text.
12. Output only JSON matching the supplied schema. Do not include markdown.
13. Set continuity_from_previous explicitly. Use "continuous" only when visible
    state should carry through the scene boundary; use a cut value for a deliberate
    change of time, place, or montage.
""".strip()


def build_planning_prompt(request: PlanningPromptRequest) -> PlanningPromptResponse:
    project_json = json.dumps(request.project.model_dump(mode="json"), indent=2)
    scene_json = json.dumps(request.screenplay_scene, indent=2)
    cues_json = json.dumps(request.audio_cues, indent=2)
    user_prompt = f"""
PROJECT BIBLE
{project_json}

SOURCE SCREENPLAY SCENE
{scene_json}

FINAL AUDIO CUES
{cues_json if request.audio_cues else "No rendered timing cues supplied. Estimate conservatively and flag no facts."}

TARGET PROVIDER
{request.provider}

Create one SceneSpec. The sequence number, scene title, narrative purpose, emotional
arc, exact dialogue, character identities, and story causality must stay faithful to
the source. Make missing visual decisions only when they do not contradict the bible.
""".strip()
    return PlanningPromptResponse(
        system_prompt=PLANNER_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=SceneSpec.model_json_schema(),
    )


def compile_scene(request: CompileSceneRequest) -> CompiledScene:
    project = request.project
    scene = request.scene
    characters = {item.character_id: item for item in project.characters}
    locations = {item.location_id: item for item in project.locations}
    warnings: list[str] = []

    _validate_scene_references(scene, characters, locations)
    warnings.extend(_continuity_warnings(scene))

    shots = [
        _compile_shot(
            project=project,
            scene=scene,
            shot=shot,
            requested_provider=request.provider,
            requested_model=request.model,
        )
        for shot in scene.shots
    ]
    return CompiledScene(scene_id=scene.scene_id, shots=shots, warnings=warnings)


def compile_sequence(request: CompileSequenceRequest) -> CompiledSequence:
    compiled = [
        compile_scene(
            CompileSceneRequest(
                project=request.project,
                scene=scene,
                provider=request.provider,
                model=request.model,
            )
        )
        for scene in request.scenes
    ]
    warnings: list[str] = []
    for previous, current in zip(request.scenes, request.scenes[1:]):
        if current.continuity_from_previous != "continuous":
            continue
        transition_warnings = _transition_warnings(
            previous.shots[-1],
            current.shots[0],
        )
        warnings.extend(
            f"Scene boundary {previous.scene_id} -> {current.scene_id}: {warning}"
            for warning in transition_warnings
        )
    return CompiledSequence(
        title=request.project.title,
        scenes=compiled,
        warnings=warnings,
    )


def _validate_scene_references(
    scene: SceneSpec,
    characters: dict[str, CharacterDefinition],
    locations: dict[str, LocationDefinition],
) -> None:
    errors: list[str] = []
    for shot in scene.shots:
        if shot.location_id not in locations:
            errors.append(f"{shot.shot_id}: unknown location_id {shot.location_id!r}")
        for character_id in shot.character_ids:
            if character_id not in characters:
                errors.append(f"{shot.shot_id}: unknown character_id {character_id!r}")

        visible_ids = {
            item.character_id
            for item in [*shot.continuity_in.characters, *shot.continuity_out.characters]
        }
        unlisted = visible_ids.difference(shot.character_ids)
        if unlisted:
            errors.append(
                f"{shot.shot_id}: continuity includes characters not listed in "
                f"character_ids: {sorted(unlisted)}"
            )
        for beat in shot.timed_beats:
            if beat.speaker_character_id and beat.speaker_character_id not in shot.character_ids:
                errors.append(
                    f"{shot.shot_id}: speaker {beat.speaker_character_id!r} is not "
                    "present in character_ids"
                )
    if errors:
        raise ValueError("; ".join(errors))


def _continuity_warnings(scene: SceneSpec) -> list[str]:
    warnings: list[str] = []
    for previous, current in zip(scene.shots, scene.shots[1:]):
        warnings.extend(_transition_warnings(previous, current))
    return warnings


def _transition_warnings(previous: ShotSpec, current: ShotSpec) -> list[str]:
    warnings: list[str] = []
    outgoing = _snapshot_facts(previous.continuity_out)
    incoming = _snapshot_facts(current.continuity_in)
    for key in sorted(outgoing.keys() & incoming.keys()):
        if outgoing[key] != incoming[key]:
            warnings.append(
                f"Continuity mismatch {previous.shot_id} -> {current.shot_id} "
                f"for {key}: {outgoing[key]!r} vs {incoming[key]!r}"
            )
    return warnings


def _snapshot_facts(snapshot: ContinuitySnapshot) -> dict[str, object]:
    facts: dict[str, object] = {
        "location_state": snapshot.location_state,
        "prop_state": tuple(snapshot.prop_state),
        "weather": snapshot.weather,
        "lighting": snapshot.lighting,
        "screen_direction": snapshot.screen_direction,
    }
    for item in snapshot.characters:
        data = item.model_dump(mode="json", exclude={"character_id"})
        for field, value in data.items():
            facts[f"character:{item.character_id}:{field}"] = (
                tuple(value) if isinstance(value, list) else value
            )
    return facts


def _compile_shot(
    *,
    project: ProjectBible,
    scene: SceneSpec,
    shot: ShotSpec,
    requested_provider: str,
    requested_model: str | None,
) -> CompiledShot:
    provider = _select_provider(requested_provider, shot)
    model = requested_model or (
        "gemini-omni-flash-preview"
        if provider == "gemini_omni"
        else "veo-3.1-generate-preview"
    )
    warnings = _shot_warnings(project, shot, provider)
    provider_duration = _provider_duration(project, shot, provider)
    reference_assets = _reference_assets(project, shot, provider)
    keyframe_reference_assets = _reference_assets(project, shot, "gemini_omni")

    start_prompt = _keyframe_prompt(project, scene, shot, frame="start")
    end_prompt = (
        _keyframe_prompt(project, scene, shot, frame="end")
        if shot.end_frame is not None
        else None
    )
    negative_prompt = _negative_prompt(project, shot)
    video_prompt = _video_prompt(project, scene, shot, provider_duration)
    provider_request, media_manifest = _provider_request(
        project=project,
        shot=shot,
        provider=provider,
        model=model,
        duration=provider_duration,
        video_prompt=video_prompt,
        negative_prompt=negative_prompt,
        reference_assets=reference_assets,
    )
    postprocess = _postprocess_plan(shot, project.fps)

    return CompiledShot(
        shot_id=shot.shot_id,
        provider=provider,
        model=model,
        provider_duration_seconds=provider_duration,
        start_keyframe_prompt=start_prompt,
        end_keyframe_prompt=end_prompt,
        video_prompt=video_prompt,
        negative_prompt=negative_prompt,
        keyframe_reference_manifest=[
            _manifest_item(asset, role=f"keyframe_reference_{index}")
            for index, asset in enumerate(keyframe_reference_assets)
        ],
        media_manifest=media_manifest,
        provider_request=provider_request,
        postprocess=postprocess,
        warnings=warnings,
    )


def _select_provider(requested: str, shot: ShotSpec) -> str:
    if requested == "auto":
        return "veo" if shot.end_frame is not None else "gemini_omni"
    if requested == "gemini_omni" and shot.end_frame is not None:
        raise ValueError(
            f"{shot.shot_id}: Gemini Omni Flash does not currently support last-frame "
            "interpolation; use provider='auto' or provider='veo'"
        )
    return requested


def _provider_duration(project: ProjectBible, shot: ShotSpec, provider: str) -> int:
    if provider == "gemini_omni":
        return max(3, min(10, math.ceil(shot.duration_seconds)))
    if shot.duration_seconds > 8:
        raise ValueError(
            f"{shot.shot_id}: Veo shots cannot exceed 8 seconds; split this shot"
        )

    has_reference_mode = shot.start_frame is None and bool(
        _reference_assets(project, shot, "veo")
    )
    if has_reference_mode or project.resolution in {"1080p", "4k"}:
        return 8
    for duration in (4, 6, 8):
        if shot.duration_seconds <= duration:
            return duration
    return 8


def _shot_warnings(project: ProjectBible, shot: ShotSpec, provider: str) -> list[str]:
    warnings: list[str] = []
    if len(shot.character_ids) > 2:
        warnings.append(
            "More than two visible characters increases identity swaps; split into "
            "singles, over-the-shoulder shots, or a simple establishing shot."
        )
    missing_refs = [
        character_id
        for character_id in shot.character_ids
        if not _character(project, character_id).reference_images
    ]
    if missing_refs and shot.start_frame is None:
        warnings.append(
            "No start frame or character reference is available for "
            f"{missing_refs}; identity consistency will rely on text alone."
        )
    if shot.audio and shot.audio.asset:
        warnings.append(
            f"{provider} does not currently consume the uploaded audio asset as a "
            "reliable generation condition; timed beats drive the performance and "
            "the supplied track is applied in post-production."
        )
    if shot.audio and shot.audio.duration_seconds:
        drift = abs(shot.audio.duration_seconds - shot.duration_seconds)
        frame_tolerance = shot.audio.sync_tolerance_frames / project.fps
        if drift > frame_tolerance:
            warnings.append(
                f"Audio duration differs from the planned shot by {drift:.3f}s, "
                f"greater than the {shot.audio.sync_tolerance_frames}-frame tolerance."
            )
    if len(shot.timed_beats) > 3:
        warnings.append(
            "More than three timed beats in one short shot may reduce prompt adherence."
        )
    return warnings


def _reference_assets(
    project: ProjectBible,
    shot: ShotSpec,
    provider: str,
) -> list[MediaAsset]:
    candidates: list[MediaAsset] = []
    for character_id in shot.character_ids:
        candidates.extend(_character(project, character_id).reference_images[:2])
    location = _location(project, shot.location_id)
    candidates.extend(location.reference_images[:1])
    unique = _unique_assets(candidates)
    return unique[: (3 if provider == "veo" else 6)]


def _unique_assets(assets: Iterable[MediaAsset]) -> list[MediaAsset]:
    seen: set[str] = set()
    result: list[MediaAsset] = []
    for asset in assets:
        if asset.asset_id not in seen:
            seen.add(asset.asset_id)
            result.append(asset)
    return result


def _video_prompt(
    project: ProjectBible,
    scene: SceneSpec,
    shot: ShotSpec,
    duration: int,
) -> str:
    location = _location(project, shot.location_id)
    characters = [_character(project, item) for item in shot.character_ids]
    identity_lines = [
        (
            f"- FICTIONAL_CHARACTER_{item.character_id}: "
            f"{item.canonical_appearance}. "
            f"Immutable: {_join(item.immutable_traits)}. "
            f"Never change: {_join(item.prohibited_changes)}."
        )
        for item in characters
    ]
    beats = [
        (
            f"[{beat.start_seconds:g}-{beat.end_seconds:g}s] {beat.visual_action}"
            + (
                f' {beat.speaker_character_id} says exactly: "{beat.exact_dialogue}"'
                if beat.exact_dialogue
                else ""
            )
            + (f" Performance: {beat.performance}." if beat.performance else "")
            + (f" Sound cue: {beat.sound}." if beat.sound else "")
        )
        for beat in shot.timed_beats
    ]
    audio_lines: list[str] = []
    if shot.audio:
        if shot.audio.ambience:
            audio_lines.append(f"Ambience: {shot.audio.ambience}.")
        if shot.audio.music:
            audio_lines.append(f"Music intent: {shot.audio.music}.")
        if shot.audio.asset:
            audio_lines.append(
                "Match mouth shapes, breathing, gesture accents, and pauses to the "
                "timed dialogue performance. Do not invent or paraphrase speech; the "
                "final supplied audio replaces or mixes with the generated soundtrack."
            )
    if not any(beat.exact_dialogue for beat in shot.timed_beats):
        audio_lines.append("No dialogue.")

    camera = shot.camera
    return "\n".join(
        [
            f"Generate exactly one {duration}-second continuous cinematic shot.",
            (
                "All depicted people are original fictional adult characters. "
                "Character IDs are production aliases and do not refer to real people."
            ),
            "Single unbroken scene. Single continuous shot. No scene cuts.",
            f"Story function: {scene.narrative_purpose} {shot.story_beat}",
            f"Visual style: {project.visual_style}. Color direction: {project.color_script}.",
            (
                f"Location {shot.location_id} ({location.name}): "
                f"{location.canonical_description}. Fixed landmarks: "
                f"{_join(location.fixed_landmarks)}. Time: {shot.time_of_day}."
            ),
            "IDENTITY LOCK:",
            *identity_lines,
            f"STATE AT FRAME 0: {_format_snapshot(shot.continuity_in)}",
            "TIMED PERFORMANCE:",
            *beats,
            (
                "CAMERA: "
                f"{camera.shot_size}, {camera.angle}, {camera.height}, "
                f"{camera.lens}; {camera.movement}. Focus: {camera.focus}. "
                f"Composition: {camera.composition}."
            ),
            f"LIGHTING: {_join(project.lighting_rules)}",
            f"VISUAL EMPHASIS: {shot.visual_emphasis}",
            "AUDIO:",
            *audio_lines,
            f"FINAL STATE: {_format_snapshot(shot.continuity_out)}",
            (
                "Preserve facial identity, hair, body proportions, wardrobe, props, "
                "spatial layout, lighting continuity, and screen direction throughout."
            ),
        ]
    )


def _keyframe_prompt(
    project: ProjectBible,
    scene: SceneSpec,
    shot: ShotSpec,
    *,
    frame: str,
) -> str:
    snapshot = shot.continuity_in if frame == "start" else shot.continuity_out
    location = _location(project, shot.location_id)
    camera = shot.camera
    character_lines = [
        (
            f"{item.character_id} ({item.name}) must match the supplied references: "
            f"{item.canonical_appearance}. Immutable traits: "
            f"{_join(item.immutable_traits)}."
        )
        for item in [_character(project, item) for item in shot.character_ids]
    ]
    temporal_instruction = (
        "Depict the exact first frame before the primary action begins."
        if frame == "start"
        else "Depict the exact final frame after the planned action resolves."
    )
    return "\n".join(
        [
            f"Create one production keyframe for {scene.scene_id}/{shot.shot_id}.",
            temporal_instruction,
            (
                f"Frame format: {project.aspect_ratio} cinematic landscape composition "
                f"for a {project.resolution} video."
            ),
            f"Style: {project.visual_style}. Color direction: {project.color_script}.",
            (
                f"Location: {location.canonical_description}. Keep these fixed: "
                f"{_join(location.fixed_landmarks)}."
            ),
            *character_lines,
            f"BLOCKING AND CONTINUITY: {_format_snapshot(snapshot)}",
            (
                f"CAMERA: {camera.shot_size}, {camera.angle}, {camera.height}, "
                f"{camera.lens}. {camera.composition}. Focus: {camera.focus}."
            ),
            f"LIGHTING: {_join(project.lighting_rules)}",
            (
                "This is a clean 24fps video keyframe: exact composition, natural "
                "anatomy, sharp identity-defining details, no motion collage, no text, "
                "no border, no captions, no extra people, no alternate wardrobe."
            ),
        ]
    )


def _negative_prompt(project: ProjectBible, shot: ShotSpec) -> str:
    return ", ".join(
        _dedupe_text(
            [
                *project.global_negative_constraints,
                *shot.negative_constraints,
                *[
                    item
                    for character_id in shot.character_ids
                    for item in _character(project, character_id).prohibited_changes
                ],
            ]
        )
    )


def _provider_request(
    *,
    project: ProjectBible,
    shot: ShotSpec,
    provider: str,
    model: str,
    duration: int,
    video_prompt: str,
    negative_prompt: str,
    reference_assets: list[MediaAsset],
) -> tuple[dict, list[dict]]:
    manifest: list[dict] = []
    if provider == "gemini_omni":
        image_index = 1
        declarations: list[str] = []
        inputs: list[dict] = []
        if shot.start_frame:
            inputs.append(_asset_input(shot.start_frame, role="first_frame"))
            manifest.append(_manifest_item(shot.start_frame, role="first_frame"))
            declarations.append(f"[# Sources <FIRST_FRAME>@Image{image_index}]")
            image_index += 1
        for reference_index, asset in enumerate(reference_assets):
            inputs.append(_asset_input(asset, role=f"reference_{reference_index}"))
            manifest.append(_manifest_item(asset, role=f"reference_{reference_index}"))
            declarations.append(
                f"[# References <IMAGE_REF_{reference_index}>@Image{image_index}]"
            )
            image_index += 1
        prompt = " ".join(declarations + [video_prompt])
        if negative_prompt:
            prompt += f"\nDo not include: {negative_prompt}."
        inputs.append({"type": "text", "text": prompt})
        task = (
            "image_to_video"
            if shot.start_frame
            else ("reference_to_video" if reference_assets else "text_to_video")
        )
        return (
            {
                "api": "interactions.create",
                "model": model,
                "input": inputs,
                "generation_config": {"video_config": {"task": task}},
                "response_format": {
                    "type": "video",
                    "aspect_ratio": project.aspect_ratio,
                    "duration": f"{duration}s",
                    "delivery": "inline",
                },
            },
            manifest,
        )

    config: dict = {
        "aspect_ratio": project.aspect_ratio,
        "resolution": project.resolution,
        "duration_seconds": duration,
        "negative_prompt": negative_prompt,
        "number_of_videos": 1,
        "person_generation": "allow_adult",
    }
    request: dict = {
        "api": "models.generate_videos",
        "model": model,
        "prompt": video_prompt,
        "config": config,
    }
    if shot.seed is not None:
        config["seed"] = shot.seed
    if shot.start_frame:
        request["image"] = _asset_pointer(shot.start_frame)
        manifest.append(_manifest_item(shot.start_frame, role="first_frame"))
        if shot.end_frame:
            config["last_frame"] = _asset_pointer(shot.end_frame)
            manifest.append(_manifest_item(shot.end_frame, role="last_frame"))
    elif reference_assets:
        config["reference_images"] = [
            {"image": _asset_pointer(asset), "reference_type": "asset"}
            for asset in reference_assets[:3]
        ]
        manifest.extend(
            _manifest_item(asset, role=f"reference_{index}")
            for index, asset in enumerate(reference_assets[:3])
        )
    return request, manifest


def _postprocess_plan(shot: ShotSpec, fps: int) -> list[dict]:
    if not shot.audio or not shot.audio.asset:
        return []
    return [
        {
            "operation": "conform_duration",
            "target_seconds": shot.duration_seconds,
            "sync_tolerance_frames": shot.audio.sync_tolerance_frames,
            "fps": fps,
        },
        {
            "operation": "audio_mux",
            "strategy": shot.audio.final_mix_strategy,
            "asset": _asset_pointer(shot.audio.asset),
            "source_start_seconds": shot.audio.source_start_seconds,
            "source_end_seconds": shot.audio.source_end_seconds,
            "preserve_generated_ambience": shot.audio.final_mix_strategy == "mix",
        },
    ]


def _format_snapshot(snapshot: ContinuitySnapshot) -> str:
    character_state = " | ".join(_format_blocking(item) for item in snapshot.characters)
    parts = [
        character_state,
        f"location state: {snapshot.location_state}",
        f"props: {_join(snapshot.prop_state)}",
        f"weather: {snapshot.weather}",
        f"lighting: {snapshot.lighting}",
        f"screen direction: {snapshot.screen_direction}",
    ]
    return "; ".join(part for part in parts if part and not part.endswith(": "))


def _format_blocking(item: CharacterBlocking) -> str:
    return (
        f"{item.character_id}: wardrobe={item.wardrobe}; position={item.screen_position}; "
        f"orientation={item.body_orientation}; gaze={item.gaze_target}; pose={item.pose}; "
        f"expression={item.expression}; action={item.action}; "
        f"held props={_join(item.held_props)}; condition={item.visible_condition}"
    )


def _character(project: ProjectBible, character_id: str) -> CharacterDefinition:
    return next(item for item in project.characters if item.character_id == character_id)


def _location(project: ProjectBible, location_id: str) -> LocationDefinition:
    return next(item for item in project.locations if item.location_id == location_id)


def _asset_pointer(asset: MediaAsset) -> dict:
    return {
        "asset_id": asset.asset_id,
        "uri": asset.uri,
        "mime_type": asset.mime_type,
    }


def _asset_input(asset: MediaAsset, *, role: str) -> dict:
    return {
        "type": "image",
        "asset": _asset_pointer(asset),
        "role": role,
    }


def _manifest_item(asset: MediaAsset, *, role: str) -> dict:
    return {
        **_asset_pointer(asset),
        "role": role,
        "description": asset.description,
    }


def _join(items: Iterable[str]) -> str:
    values = [item.strip() for item in items if item and item.strip()]
    return ", ".join(values) if values else "none specified"


def _dedupe_text(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        normalized = item.strip().lower()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(item.strip())
    return result
