from __future__ import annotations

from copy import deepcopy

import pytest

from app.services.scene_pipeline import (
    build_planning_prompt,
    compile_scene,
    compile_sequence,
)
from app.video_models import (
    CompileSceneRequest,
    CompileSequenceRequest,
    PlanningPromptRequest,
)


def sample_request() -> dict:
    maya_ref = {
        "asset_id": "maya-front",
        "uri": "/assets/maya-front.png",
        "mime_type": "image/png",
        "description": "canonical front view",
    }
    return {
        "project": {
            "title": "The Midnight Melody",
            "logline": "A violinist returns to the theater where her life broke.",
            "visual_style": "grounded neo-noir drama, photorealistic 35mm film",
            "aspect_ratio": "16:9",
            "resolution": "720p",
            "color_script": "cold blue shadows with dim amber practical lamps",
            "lighting_rules": ["moonlight is always camera-left", "dust catches the backlight"],
            "camera_rules": ["restrained dolly movement", "preserve the 180-degree line"],
            "characters": [
                {
                    "character_id": "maya",
                    "name": "Maya",
                    "canonical_appearance": (
                        "Indian woman in her early thirties, tired almond-shaped brown "
                        "eyes, oval face, shoulder-length wavy black hair"
                    ),
                    "immutable_traits": ["small scar through left eyebrow"],
                    "default_wardrobe": "charcoal wool coat over black concert dress",
                    "reference_images": [maya_ref],
                    "prohibited_changes": ["never remove the left-eyebrow scar"],
                }
            ],
            "locations": [
                {
                    "location_id": "theater-stage",
                    "name": "Abandoned Theater Stage",
                    "canonical_description": (
                        "dusty proscenium stage, torn burgundy curtains, empty red seats, "
                        "rain leaking through the roof"
                    ),
                    "fixed_landmarks": ["cracked gold proscenium arch", "upright piano stage-right"],
                }
            ],
        },
        "scene": {
            "scene_id": "scene-001",
            "sequence_number": 1,
            "title": "The Forgotten Stage",
            "narrative_purpose": "Introduce Maya and turn nostalgia into unease.",
            "emotional_arc": "calm to tension",
            "shots": [
                {
                    "shot_id": "scene-001-shot-001",
                    "title": "Maya raises the bow",
                    "story_beat": "Maya confronts the stage for the first time in five years.",
                    "duration_seconds": 6,
                    "location_id": "theater-stage",
                    "time_of_day": "midnight",
                    "character_ids": ["maya"],
                    "camera": {
                        "shot_size": "medium-wide",
                        "angle": "three-quarter frontal",
                        "lens": "40mm spherical",
                        "height": "eye level",
                        "movement": "very slow dolly in",
                        "focus": "Maya's eyes and violin",
                        "composition": "Maya left of center, empty auditorium behind her",
                    },
                    "continuity_in": {
                        "characters": [
                            {
                                "character_id": "maya",
                                "wardrobe": "charcoal wool coat over black concert dress",
                                "screen_position": "left third",
                                "body_orientation": "three-quarter toward camera-right",
                                "gaze_target": "the empty auditorium",
                                "pose": "violin lowered in left hand",
                                "expression": "guarded and nostalgic",
                                "action": "still",
                                "held_props": ["old brown violin", "bow"],
                                "visible_condition": "coat shoulders wet from rain",
                            }
                        ],
                        "location_state": "stage empty; torn curtains still",
                        "prop_state": ["violin lowered", "bow lowered"],
                        "weather": "heavy rain outside and roof drips",
                        "lighting": "cold moonlight camera-left, weak amber work light stage-right",
                        "screen_direction": "Maya faces camera-right",
                    },
                    "continuity_out": {
                        "characters": [
                            {
                                "character_id": "maya",
                                "wardrobe": "charcoal wool coat over black concert dress",
                                "screen_position": "left third",
                                "body_orientation": "three-quarter toward camera-right",
                                "gaze_target": "the violin fingerboard",
                                "pose": "violin under chin and bow raised above strings",
                                "expression": "nervous resolve",
                                "action": "holds before the first note",
                                "held_props": ["old brown violin", "bow"],
                                "visible_condition": "coat shoulders wet from rain",
                            }
                        ],
                        "location_state": "stage empty; torn curtains stir slightly",
                        "prop_state": ["violin under chin", "bow raised"],
                        "weather": "heavy rain outside and roof drips",
                        "lighting": "cold moonlight camera-left, weak amber work light stage-right",
                        "screen_direction": "Maya faces camera-right",
                    },
                    "timed_beats": [
                        {
                            "start_seconds": 0,
                            "end_seconds": 2,
                            "visual_action": "Maya looks across the empty auditorium and inhales",
                            "sound": "rain on the roof and a distant roof drip",
                        },
                        {
                            "start_seconds": 2,
                            "end_seconds": 4.6,
                            "visual_action": "she lifts the violin under her chin and raises the bow",
                            "speaker_character_id": "maya",
                            "exact_dialogue": "I thought I'd forgotten you.",
                            "performance": "a nearly inaudible nervous whisper",
                        },
                        {
                            "start_seconds": 4.6,
                            "end_seconds": 6,
                            "visual_action": "she freezes with the bow just above the strings",
                            "sound": "only rain; no violin note yet",
                        },
                    ],
                    "start_frame": {
                        "asset_id": "scene-001-shot-001-start",
                        "uri": "/assets/scene-001-shot-001-start.png",
                        "mime_type": "image/png",
                    },
                    "end_frame": {
                        "asset_id": "scene-001-shot-001-end",
                        "uri": "/assets/scene-001-shot-001-end.png",
                        "mime_type": "image/png",
                    },
                    "audio": {
                        "asset": {
                            "asset_id": "scene-001-shot-001-audio",
                            "uri": "/audio/scene-001-shot-001.wav",
                            "mime_type": "audio/wav",
                        },
                        "duration_seconds": 6,
                        "final_mix_strategy": "replace",
                        "ambience": "heavy rain resonating through a large empty theater",
                    },
                    "visual_emphasis": "subtle eye movement, wet wool texture, suspended dust",
                }
            ],
        },
        "provider": "auto",
    }


def test_auto_routes_last_frame_to_veo_and_keeps_audio_for_post() -> None:
    result = compile_scene(CompileSceneRequest.model_validate(sample_request()))
    shot = result.shots[0]

    assert shot.provider == "veo"
    assert shot.provider_duration_seconds == 6
    assert shot.provider_request["image"]["asset_id"].endswith("-start")
    assert shot.provider_request["config"]["last_frame"]["asset_id"].endswith("-end")
    assert "reference_images" not in shot.provider_request["config"]
    assert shot.postprocess[-1]["operation"] == "audio_mux"
    assert shot.postprocess[-1]["strategy"] == "replace"
    assert 'says exactly: "I thought I\'d forgotten you."' in shot.video_prompt
    assert "Single continuous shot. No scene cuts." in shot.video_prompt
    assert any("does not currently consume" in warning for warning in shot.warnings)


def test_omni_rejects_last_frame_instead_of_silently_ignoring_it() -> None:
    payload = sample_request()
    payload["provider"] = "gemini_omni"
    with pytest.raises(ValueError, match="does not currently support last-frame"):
        compile_scene(CompileSceneRequest.model_validate(payload))


def test_veo_reference_mode_uses_at_most_three_assets_and_eight_seconds() -> None:
    payload = sample_request()
    shot = payload["scene"]["shots"][0]
    shot["start_frame"] = None
    shot["end_frame"] = None
    shot["audio"] = None
    payload["provider"] = "veo"

    result = compile_scene(CompileSceneRequest.model_validate(payload))
    compiled = result.shots[0]
    assert compiled.provider_duration_seconds == 8
    references = compiled.provider_request["config"]["reference_images"]
    assert len(references) == 1
    assert references[0]["image"]["asset_id"] == "maya-front"
    assert "image" not in compiled.provider_request


def test_continuity_mismatch_is_reported() -> None:
    payload = sample_request()
    second = deepcopy(payload["scene"]["shots"][0])
    second["shot_id"] = "scene-001-shot-002"
    second["end_frame"] = None
    second["continuity_in"]["characters"][0]["wardrobe"] = "bright red coat"
    payload["scene"]["shots"].append(second)

    result = compile_scene(CompileSceneRequest.model_validate(payload))
    assert any("wardrobe" in warning for warning in result.warnings)


def test_planning_prompt_includes_schema_audio_and_stable_ids() -> None:
    payload = sample_request()
    request = PlanningPromptRequest(
        project=payload["project"],
        screenplay_scene={
            "sequence_number": 1,
            "title": "The Forgotten Stage",
            "dialogue": [
                {
                    "character_name": "MAYA",
                    "text": "I thought I'd forgotten you.",
                }
            ],
        },
        audio_cues=[
            {
                "speaker": "MAYA",
                "text": "I thought I'd forgotten you.",
                "start": 2.0,
                "end": 4.6,
            }
        ],
    )
    result = build_planning_prompt(request)
    assert "continuity_out of shot N" in result.system_prompt
    assert "maya" in result.user_prompt
    assert "4.6" in result.user_prompt
    assert result.response_schema["title"] == "SceneSpec"


def test_sequence_checks_only_continuous_scene_boundaries() -> None:
    payload = sample_request()
    first = payload["scene"]
    second = deepcopy(first)
    second["scene_id"] = "scene-002"
    second["sequence_number"] = 2
    second["shots"][0]["shot_id"] = "scene-002-shot-001"
    second["shots"][0]["continuity_in"]["characters"][0]["wardrobe"] = "bright red coat"
    request = {
        "project": payload["project"],
        "scenes": [first, second],
        "provider": "auto",
    }

    result = compile_sequence(CompileSequenceRequest.model_validate(request))
    assert any("Scene boundary" in warning for warning in result.warnings)

    request["scenes"][1]["continuity_from_previous"] = "time_cut"
    result = compile_sequence(CompileSequenceRequest.model_validate(request))
    assert result.warnings == []
