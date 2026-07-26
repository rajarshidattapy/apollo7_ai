"""Render the usable two-scene excerpt of The Midnight Melody with Veo 3.1.

Run from GenAI_Microservice:
    GEMINI_API_KEY=... python render_midnight_melody.py
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from app.services.gemini_media import GeminiMediaClient
from app.services.scene_pipeline import compile_scene
from app.video_models import CompiledScene, CompileSceneRequest

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "video_assets" / "midnight_melody"
OUTPUT = ASSETS / "video"


def project_bible() -> dict:
    return {
        "title": "The Midnight Melody",
        "logline": "A violinist returns to the theater where her life broke.",
        "visual_style": (
            "grounded neo-noir drama, photorealistic live-action 35mm film, "
            "natural skin and wet fabric texture, subtle film grain"
        ),
        "aspect_ratio": "16:9",
        "resolution": "720p",
        "color_script": "cold blue-black shadows with weak amber practical light",
        "lighting_rules": [
            "cold moonlight remains camera-left",
            "weak amber practical remains stage-right",
            "rain and suspended dust catch the backlight",
        ],
        "camera_rules": [
            "single continuous shot with no cuts",
            "restrained physically plausible movement",
            "preserve screen direction",
        ],
        "world_rules": [
            "the theater has been abandoned for five years",
            "heavy rain continues throughout the sequence",
        ],
        "global_negative_constraints": [
            "no identity drift",
            "no wardrobe changes",
            "no extra people",
            "no duplicated limbs, instruments, or props",
            "no subtitles, captions, signs, logos, or visible watermarks",
            "no unrequested cuts or camera jumps",
        ],
        "characters": [
            {
                "character_id": "maya",
                "name": "Maya",
                "canonical_appearance": (
                    "Indian woman in her early thirties, oval face, tired "
                    "almond-shaped warm-brown eyes, shoulder-length naturally "
                    "wavy black hair, slim-to-average build"
                ),
                "immutable_traits": ["small thin scar crossing her left eyebrow"],
                "default_wardrobe": (
                    "rain-wet charcoal wool coat over a simple black concert "
                    "dress, opaque black tights, black ankle boots"
                ),
                "reference_images": [
                    {
                        "asset_id": "maya-angle-grid",
                        "uri": str((ASSETS / "characters" / "maya-angle-grid.png").resolve()),
                        "mime_type": "image/png",
                        "description": "canonical four-view Maya identity sheet",
                    }
                ],
                "voice_description": (
                    "quiet adult Indian English voice, emotionally guarded whisper"
                ),
                "prohibited_changes": [
                    "never remove or move the left-eyebrow scar",
                    "never change Maya's coat or dress in this sequence",
                ],
            },
            {
                "character_id": "arjun",
                "name": "Arjun",
                "canonical_appearance": (
                    "Indian man in his early thirties, lean athletic build, "
                    "short curly black hair, close-trimmed beard, deep-set brown eyes"
                ),
                "immutable_traits": ["thin silver ring on his right hand"],
                "default_wardrobe": (
                    "rain-darkened navy field jacket over a plain gray shirt, "
                    "dark trousers and black boots"
                ),
                "reference_images": [
                    {
                        "asset_id": "arjun-angle-grid",
                        "uri": str(
                            (ASSETS / "characters" / "arjun-angle-grid.png").resolve()
                        ),
                        "mime_type": "image/png",
                        "description": "canonical eight-view Arjun identity sheet",
                    }
                ],
                "voice_description": (
                    "low adult Indian English voice, tightly controlled and afraid"
                ),
                "prohibited_changes": [
                    "never change Arjun's navy jacket or gray shirt in this sequence"
                ],
            },
        ],
        "locations": [
            {
                "location_id": "abandoned-theater",
                "name": "Abandoned Theater",
                "canonical_description": (
                    "decaying proscenium theater with torn burgundy curtains, "
                    "cracked gilt ornament, empty red seats, ornate balcony rail, "
                    "upright piano stage-right, and rain leaking through the roof"
                ),
                "fixed_landmarks": [
                    "cracked gold proscenium arch",
                    "upright piano stage-right",
                    "ornate decaying balcony above the auditorium",
                ],
            }
        ],
    }


def maya_scene(project: dict) -> CompileSceneRequest:
    start = (ASSETS / "keyframes" / "scene-001-shot-001-start.png").resolve()
    end = (ASSETS / "keyframes" / "scene-001-shot-001-end.png").resolve()
    state_in = {
        "characters": [
            {
                "character_id": "maya",
                "wardrobe": (
                    "rain-wet charcoal wool coat over black concert dress, "
                    "black tights and ankle boots"
                ),
                "screen_position": "left third",
                "body_orientation": "three-quarter toward camera-right",
                "gaze_target": "the dark empty auditorium",
                "pose": "violin lowered in left hand, bow lowered in right hand",
                "expression": "guarded, nostalgic, exhausted",
                "action": "motionless after stepping onto the stage",
                "held_props": ["one old brown violin", "one violin bow"],
                "visible_condition": "coat shoulders wet with rain",
            }
        ],
        "location_state": "empty stage; torn curtains still; auditorium dark",
        "prop_state": ["violin lowered", "bow lowered", "piano untouched"],
        "weather": "heavy rain and roof drips",
        "lighting": "cold moonlight camera-left; weak amber practical stage-right",
        "screen_direction": "Maya faces camera-right",
    }
    state_out = {
        "characters": [
            {
                "character_id": "maya",
                "wardrobe": (
                    "rain-wet charcoal wool coat over black concert dress, "
                    "black tights and ankle boots"
                ),
                "screen_position": "left third",
                "body_orientation": "three-quarter toward camera-right",
                "gaze_target": "the violin fingerboard",
                "pose": "violin under chin, bow touching the strings",
                "expression": "nervous resolve and disturbed recognition",
                "action": "finishes one wrong distorted violin note",
                "held_props": ["one old brown violin", "one violin bow"],
                "visible_condition": "coat shoulders wet with rain",
            }
        ],
        "location_state": "empty stage; torn curtains stir slightly",
        "prop_state": ["violin under chin", "bow on strings", "piano untouched"],
        "weather": "heavy rain and roof drips",
        "lighting": "cold moonlight camera-left; weak amber practical stage-right",
        "screen_direction": "Maya faces camera-right",
    }
    return CompileSceneRequest.model_validate(
        {
            "project": project,
            "provider": "veo",
            "model": "veo-3.1-generate-preview",
            "scene": {
                "scene_id": "scene-001",
                "sequence_number": 1,
                "title": "The Forgotten Stage",
                "narrative_purpose": (
                    "Introduce Maya, her history with the theater, and the uncanny note."
                ),
                "emotional_arc": "guarded nostalgia to supernatural unease",
                "continuity_from_previous": "not_applicable",
                "shots": [
                    {
                        "shot_id": "scene-001-shot-001",
                        "title": "Maya raises the violin",
                        "story_beat": (
                            "Maya addresses the abandoned theater, raises her "
                            "instrument, and plays one wrong memory-like note."
                        ),
                        "duration_seconds": 8,
                        "location_id": "abandoned-theater",
                        "time_of_day": "midnight",
                        "character_ids": ["maya"],
                        "camera": {
                            "shot_size": "medium-wide",
                            "angle": "three-quarter frontal",
                            "lens": "40mm spherical",
                            "height": "eye level",
                            "movement": "almost imperceptible slow dolly in",
                            "focus": "Maya's eyes, hands, violin, and bow",
                            "composition": (
                                "Maya left third, empty auditorium behind, piano far right"
                            ),
                        },
                        "continuity_in": state_in,
                        "continuity_out": state_out,
                        "timed_beats": [
                            {
                                "start_seconds": 0,
                                "end_seconds": 1.8,
                                "visual_action": (
                                    "Maya stands still and breathes while rain "
                                    "hammers the roof"
                                ),
                                "sound": "heavy rain, roof drips, empty theater room tone",
                            },
                            {
                                "start_seconds": 1.8,
                                "end_seconds": 4.2,
                                "visual_action": (
                                    "Maya whispers to the empty auditorium, then "
                                    "lowers her gaze to the violin"
                                ),
                                "speaker_character_id": "maya",
                                "exact_dialogue": "I thought I'd forgotten you.",
                                "performance": (
                                    "quiet nervous adult Indian English whisper, "
                                    "precise natural lip movement"
                                ),
                            },
                            {
                                "start_seconds": 4.2,
                                "end_seconds": 7,
                                "visual_action": (
                                    "she slowly lifts the violin under her chin "
                                    "and brings the bow to the strings"
                                ),
                                "sound": "coat and wood move subtly under the rain",
                            },
                            {
                                "start_seconds": 7,
                                "end_seconds": 8,
                                "visual_action": (
                                    "she draws one short bow stroke and reacts "
                                    "to the wrong distorted note"
                                ),
                                "sound": (
                                    "one isolated violin note, subtly warped and "
                                    "unsettling, then an abrupt decay"
                                ),
                            },
                        ],
                        "start_frame": {
                            "asset_id": "scene-001-shot-001-start",
                            "uri": str(start),
                            "mime_type": "image/png",
                        },
                        "end_frame": {
                            "asset_id": "scene-001-shot-001-end",
                            "uri": str(end),
                            "mime_type": "image/png",
                        },
                        "audio": {
                            "dialogue_is_final": True,
                            "final_mix_strategy": "model_native",
                            "ambience": (
                                "heavy rain and resonant drips in a huge empty theater"
                            ),
                            "music": "no score",
                        },
                        "visual_emphasis": (
                            "subtle eye movement, wet wool, violin grip, suspended dust"
                        ),
                        "negative_constraints": [
                            "no Arjun visible",
                            "no violin music before the final second",
                            "no camera cut",
                        ],
                        "seed": 19472,
                    }
                ],
            },
        }
    )


def arjun_scene(project: dict) -> CompileSceneRequest:
    start = (ASSETS / "keyframes" / "scene-002-shot-001-start.png").resolve()
    end = (ASSETS / "keyframes" / "scene-002-shot-001-end.png").resolve()
    state_in = {
        "characters": [
            {
                "character_id": "arjun",
                "wardrobe": (
                    "rain-darkened navy field jacket, gray shirt, dark trousers, "
                    "black boots, silver right-hand ring"
                ),
                "screen_position": "right third behind balcony rail",
                "body_orientation": "toward camera-left and the off-screen stage",
                "gaze_target": "off-screen Maya on the stage",
                "pose": "right hand grips wet balcony rail; body frozen upright",
                "expression": "stunned recognition and guilt",
                "action": "watches without moving",
                "held_props": [],
                "visible_condition": "jacket wet from rain",
            }
        ],
        "location_state": "balcony empty; stage far below; rail wet",
        "prop_state": ["right hand on balcony rail"],
        "weather": "heavy rain and roof drips",
        "lighting": "blue-black shadow with narrow amber edge light",
        "screen_direction": "Arjun looks camera-left toward Maya",
    }
    state_out = {
        "characters": [
            {
                "character_id": "arjun",
                "wardrobe": (
                    "rain-darkened navy field jacket, gray shirt, dark trousers, "
                    "black boots, silver right-hand ring"
                ),
                "screen_position": "right third behind balcony rail",
                "body_orientation": "toward camera-left and the off-screen stage",
                "gaze_target": "off-screen Maya on the stage",
                "pose": "right hand remains on rail; torso leaned slightly forward",
                "expression": "urgent fear",
                "action": "finishes warning Maya and remains tense",
                "held_props": [],
                "visible_condition": "jacket wet from rain",
            }
        ],
        "location_state": "balcony empty; stage far below; rail wet",
        "prop_state": ["right hand on balcony rail"],
        "weather": "heavy rain and roof drips",
        "lighting": "blue-black shadow with narrow amber edge light",
        "screen_direction": "Arjun looks camera-left toward Maya",
    }
    return CompileSceneRequest.model_validate(
        {
            "project": project,
            "provider": "veo",
            "model": "veo-3.1-generate-preview",
            "scene": {
                "scene_id": "scene-002",
                "sequence_number": 2,
                "title": "The Shadowed Balcony",
                "narrative_purpose": "Reveal Arjun and establish his fear of the melody.",
                "emotional_arc": "frozen guilt to urgent warning",
                "continuity_from_previous": "continuous",
                "shots": [
                    {
                        "shot_id": "scene-002-shot-001",
                        "title": "Arjun warns Maya",
                        "story_beat": (
                            "Arjun emerges emotionally from the shadow and warns "
                            "Maya without leaving the balcony."
                        ),
                        "duration_seconds": 8,
                        "location_id": "abandoned-theater",
                        "time_of_day": "midnight",
                        "character_ids": ["arjun"],
                        "camera": {
                            "shot_size": "medium",
                            "angle": "three-quarter frontal from inside balcony",
                            "lens": "65mm spherical",
                            "height": "eye level",
                            "movement": "locked camera with a barely perceptible push in",
                            "focus": "Arjun's eyes and gripping right hand",
                            "composition": (
                                "Arjun right third behind rail; stage blurred far below"
                            ),
                        },
                        "continuity_in": state_in,
                        "continuity_out": state_out,
                        "timed_beats": [
                            {
                                "start_seconds": 0,
                                "end_seconds": 2.4,
                                "visual_action": (
                                    "Arjun remains frozen, eyes fixed on off-screen Maya"
                                ),
                                "sound": (
                                    "the distorted violin note decays into heavy rain"
                                ),
                            },
                            {
                                "start_seconds": 2.4,
                                "end_seconds": 4.7,
                                "visual_action": (
                                    "his right hand tightens on the rail and he "
                                    "leans slightly into the amber edge light"
                                ),
                                "performance": "restrained guilt turning to fear",
                                "sound": "wet metal creaks quietly under his grip",
                            },
                            {
                                "start_seconds": 4.7,
                                "end_seconds": 7.3,
                                "visual_action": (
                                    "Arjun gives a quiet urgent warning toward "
                                    "off-screen Maya"
                                ),
                                "speaker_character_id": "arjun",
                                "exact_dialogue": "Maya... don't play it.",
                                "performance": (
                                    "low frightened adult Indian English voice, "
                                    "natural precise lip movement, no shout"
                                ),
                            },
                            {
                                "start_seconds": 7.3,
                                "end_seconds": 8,
                                "visual_action": (
                                    "he holds the gaze and waits, breathing shallowly"
                                ),
                                "sound": "only rain and theater room tone",
                            },
                        ],
                        "start_frame": {
                            "asset_id": "scene-002-shot-001-start",
                            "uri": str(start),
                            "mime_type": "image/png",
                        },
                        "end_frame": {
                            "asset_id": "scene-002-shot-001-end",
                            "uri": str(end),
                            "mime_type": "image/png",
                        },
                        "audio": {
                            "dialogue_is_final": True,
                            "final_mix_strategy": "model_native",
                            "ambience": (
                                "heavy rain and distant theater resonance"
                            ),
                            "music": "no score",
                        },
                        "visual_emphasis": (
                            "micro-expression, hand tension, restrained lean, wet jacket"
                        ),
                        "negative_constraints": [
                            "no Maya visible",
                            "no shouting",
                            "no large gesture",
                            "no camera cut",
                        ],
                        "seed": 28411,
                    }
                ],
            },
        }
    )


def concatenate(shots: list[Path], output: Path) -> None:
    command = ["ffmpeg", "-y"]
    for shot in shots:
        command.extend(["-i", str(shot)])
    command.extend(
        [
            "-filter_complex",
            (
                "[0:v]setpts=PTS-STARTPTS[v0];[0:a]asetpts=PTS-STARTPTS[a0];"
                "[1:v]setpts=PTS-STARTPTS[v1];[1:a]asetpts=PTS-STARTPTS[a1];"
                "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
            ),
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(output),
        ]
    )
    subprocess.run(command, check=True)


def anonymize_provider_prompt(scene: CompiledScene) -> CompiledScene:
    """Keep story names in manifests but avoid Veo treating them as real people."""

    replacements = (
        ("Maya... don't play it.", "Please... don't play it."),
        ("Maya", "the fictional violinist"),
        ("maya", "CHARACTER_A"),
        ("Arjun", "the fictional observer"),
        ("arjun", "CHARACTER_B"),
    )
    for shot in scene.shots:
        for old, new in replacements:
            shot.video_prompt = shot.video_prompt.replace(old, new)
            shot.negative_prompt = shot.negative_prompt.replace(old, new)
        shot.video_prompt = (
            "All people depicted are original fictional adult characters created "
            "for this story; they are not real people or public figures.\n"
            + shot.video_prompt
        )
        shot.provider_request["prompt"] = shot.video_prompt
        shot.provider_request["config"]["negative_prompt"] = shot.negative_prompt
    return scene


def render(api_key: str) -> Path:
    if not api_key:
        raise ValueError("GEMINI_API_KEY is required")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    project = project_bible()
    requests = [maya_scene(project), arjun_scene(project)]
    compiled: list[CompiledScene] = [
        anonymize_provider_prompt(compile_scene(request)) for request in requests
    ]
    client = GeminiMediaClient(api_key)
    shot_paths: list[Path] = []
    for scene in compiled:
        (OUTPUT / f"{scene.scene_id}-compiled.json").write_text(
            json.dumps(scene.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
        shot = scene.shots[0]
        output = OUTPUT / f"{shot.shot_id}.mp4"
        client.generate_video(shot, output, timeout_seconds=900)
        shot_paths.append(output)
    final = OUTPUT / "the-midnight-melody-example.mp4"
    concatenate(shot_paths, final)
    return final


if __name__ == "__main__":
    import os

    path = render(os.environ.get("GEMINI_API_KEY", ""))
    print(path)
