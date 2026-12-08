from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from app.services.gemini_media import GeminiMediaClient, mux_audio
from app.services.scene_pipeline import build_planning_prompt, compile_scene
from app.video_models import (
    CompiledScene,
    CompileSceneRequest,
    MediaAsset,
    PlanningPromptRequest,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="OrpheusAI scene/video pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)

    planning = subparsers.add_parser(
        "planning-prompt",
        help="turn screenplay input into an LLM planning prompt and response schema",
    )
    planning.add_argument("request", type=Path)
    planning.add_argument("--output", type=Path, required=True)

    plan = subparsers.add_parser(
        "plan-scene",
        help="call Gemini to turn screenplay input into a production SceneSpec",
    )
    plan.add_argument("request", type=Path)
    plan.add_argument("--output", type=Path, required=True)
    plan.add_argument(
        "--model",
        default=os.getenv("GEMINI_PLANNER_MODEL", "gemini-3.5-flash"),
    )

    compile_parser = subparsers.add_parser(
        "compile",
        help="compile a production SceneSpec into keyframe/video provider requests",
    )
    compile_parser.add_argument("request", type=Path)
    compile_parser.add_argument("--output", type=Path, required=True)

    keyframe = subparsers.add_parser(
        "generate-keyframe",
        help="generate a start or end keyframe from a compiled shot",
    )
    keyframe.add_argument("compiled_scene", type=Path)
    keyframe.add_argument("--shot-id", required=True)
    keyframe.add_argument("--frame", choices=["start", "end"], required=True)
    keyframe.add_argument("--output", type=Path, required=True)

    generate = subparsers.add_parser(
        "generate-shot",
        help="execute one compiled Gemini Omni Flash or Veo shot",
    )
    generate.add_argument("compiled_scene", type=Path)
    generate.add_argument("--shot-id", required=True)
    generate.add_argument("--output", type=Path, required=True)

    mux = subparsers.add_parser("mux-audio", help="replace or mix a final audio track")
    mux.add_argument("--video", type=Path, required=True)
    mux.add_argument("--audio", type=Path, required=True)
    mux.add_argument("--output", type=Path, required=True)
    mux.add_argument("--strategy", choices=["replace", "mix"], default="replace")

    args = parser.parse_args()
    if args.command == "planning-prompt":
        request = PlanningPromptRequest.model_validate_json(
            args.request.read_text(encoding="utf-8")
        )
        _write_json(args.output, build_planning_prompt(request).model_dump(mode="json"))
        return
    if args.command == "compile":
        request = CompileSceneRequest.model_validate_json(
            args.request.read_text(encoding="utf-8")
        )
        _write_json(args.output, compile_scene(request).model_dump(mode="json"))
        return
    if args.command == "plan-scene":
        request = PlanningPromptRequest.model_validate_json(
            args.request.read_text(encoding="utf-8")
        )
        api_key = os.getenv("GEMINI_API_KEY", "")
        scene = GeminiMediaClient(api_key).plan_scene(request, model=args.model)
        _write_json(args.output, scene.model_dump(mode="json"))
        return
    if args.command == "generate-shot":
        compiled = CompiledScene.model_validate_json(
            args.compiled_scene.read_text(encoding="utf-8")
        )
        shot = _find_shot(compiled, args.shot_id)
        api_key = os.getenv("GEMINI_API_KEY", "")
        GeminiMediaClient(api_key).generate_video(shot, args.output)
        return
    if args.command == "generate-keyframe":
        compiled = CompiledScene.model_validate_json(
            args.compiled_scene.read_text(encoding="utf-8")
        )
        shot = _find_shot(compiled, args.shot_id)
        prompt = (
            shot.start_keyframe_prompt
            if args.frame == "start"
            else shot.end_keyframe_prompt
        )
        if not prompt:
            raise SystemExit(f"{shot.shot_id} has no end-keyframe plan")
        references = [
            MediaAsset.model_validate(item)
            for item in shot.keyframe_reference_manifest
        ]
        api_key = os.getenv("GEMINI_API_KEY", "")
        GeminiMediaClient(api_key).generate_keyframe(
            prompt=prompt,
            references=references,
            output_path=args.output,
        )
        return
    mux_audio(
        video_path=args.video,
        audio_path=args.audio,
        output_path=args.output,
        strategy=args.strategy,
    )


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _find_shot(compiled: CompiledScene, shot_id: str):
    shot = next((item for item in compiled.shots if item.shot_id == shot_id), None)
    if not shot:
        raise SystemExit(f"Unknown shot id: {shot_id}")
    return shot


if __name__ == "__main__":
    main()
