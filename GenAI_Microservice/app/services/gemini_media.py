from __future__ import annotations

import base64
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.services.scene_pipeline import build_planning_prompt
from app.video_models import (
    CompiledShot,
    MediaAsset,
    PlanningPromptRequest,
    SceneSpec,
)


class GeminiMediaClient:
    """Thin execution layer for prompts compiled by scene_pipeline."""

    def __init__(self, api_key: str, *, poll_interval_seconds: int = 10) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required")
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise RuntimeError(
                "google-genai is required; install GenAI_Microservice/requirements.txt"
            ) from exc
        self._types = types
        self._client = genai.Client(api_key=api_key)
        self._poll_interval_seconds = poll_interval_seconds

    def plan_scene(
        self,
        request: PlanningPromptRequest,
        *,
        model: str = "gemini-3.5-flash",
    ) -> SceneSpec:
        """Run the director prompt with structured output."""

        prompt = build_planning_prompt(request)
        response = self._client.models.generate_content(
            model=model,
            contents=prompt.user_prompt,
            config=self._types.GenerateContentConfig(
                system_instruction=prompt.system_prompt,
                response_mime_type="application/json",
                response_schema=SceneSpec,
            ),
        )
        if not response.text:
            raise RuntimeError("Gemini planner returned no JSON")
        return SceneSpec.model_validate_json(response.text)

    def generate_keyframe(
        self,
        *,
        prompt: str,
        references: list[MediaAsset],
        output_path: Path,
        model: str = "gemini-3.1-flash-image",
    ) -> Path:
        """Generate one keyframe while conditioning on canonical references."""

        contents: list[Any] = [
            self._types.Part.from_bytes(
                data=_read_asset_bytes(asset),
                mime_type=asset.mime_type,
            )
            for asset in references
        ]
        contents.append(prompt)
        response = self._client.models.generate_content(
            model=model,
            contents=contents,
            config={"response_modalities": ["IMAGE"]},
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        for part in response.parts or []:
            if not part.inline_data or not (
                part.inline_data.mime_type or ""
            ).startswith("image/"):
                continue
            image = part.as_image()
            if image is not None:
                image.save(str(output_path))
                return output_path
        raise RuntimeError("Gemini returned no keyframe image")

    def generate_video(
        self,
        compiled: CompiledShot,
        output_path: Path,
        *,
        timeout_seconds: int = 600,
    ) -> Path:
        if compiled.provider == "gemini_omni":
            return self._generate_omni(compiled, output_path)
        return self._generate_veo(compiled, output_path, timeout_seconds)

    def _generate_omni(self, compiled: CompiledShot, output_path: Path) -> Path:
        payload = compiled.provider_request
        inputs: list[dict[str, Any]] = []
        for item in payload["input"]:
            if item["type"] == "text":
                inputs.append(item)
                continue
            asset = MediaAsset.model_validate(item["asset"])
            inputs.append(
                {
                    "type": "image",
                    "data": base64.b64encode(_read_asset_bytes(asset)).decode("ascii"),
                    "mime_type": asset.mime_type,
                }
            )
        interaction = self._client.interactions.create(
            model=payload["model"],
            input=inputs,
            generation_config=payload["generation_config"],
            response_format=payload["response_format"],
        )
        video = interaction.output_video
        if not video or not video.data:
            raise RuntimeError("Gemini Omni Flash returned no inline video data")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(base64.b64decode(video.data))
        return output_path

    def _generate_veo(
        self,
        compiled: CompiledShot,
        output_path: Path,
        timeout_seconds: int,
    ) -> Path:
        payload = compiled.provider_request
        raw_config = dict(payload["config"])
        # The Gemini API currently rejects seed even though it is available in
        # some Veo/Vertex configurations. This client is API-key/MLDev backed.
        raw_config.pop("seed", None)
        image = None
        if payload.get("image"):
            image = _sdk_image(self._types, MediaAsset.model_validate(payload["image"]))
        if raw_config.get("last_frame"):
            raw_config["last_frame"] = _sdk_image(
                self._types,
                MediaAsset.model_validate(raw_config["last_frame"]),
            )
        if raw_config.get("reference_images"):
            raw_config["reference_images"] = [
                self._types.VideoGenerationReferenceImage(
                    image=_sdk_image(
                        self._types,
                        MediaAsset.model_validate(item["image"]),
                    ),
                    reference_type=item["reference_type"],
                )
                for item in raw_config["reference_images"]
            ]
        operation = self._client.models.generate_videos(
            model=payload["model"],
            prompt=payload["prompt"],
            image=image,
            config=self._types.GenerateVideosConfig(**raw_config),
        )
        deadline = time.monotonic() + timeout_seconds
        while not operation.done:
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Veo generation exceeded {timeout_seconds} seconds; operation "
                    f"name is {operation.name}"
                )
            time.sleep(self._poll_interval_seconds)
            operation = self._client.operations.get(operation)

        generated = (operation.response.generated_videos if operation.response else None) or []
        if not generated:
            reasons = (
                operation.response.rai_media_filtered_reasons
                if operation.response
                else None
            )
            raise RuntimeError(f"Veo returned no video; filter reasons: {reasons}")
        video = generated[0].video
        self._client.files.download(file=video)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        video.save(str(output_path))
        return output_path


def mux_audio(
    *,
    video_path: Path,
    audio_path: Path,
    output_path: Path,
    strategy: str = "replace",
    audio_start_seconds: float = 0,
    audio_duration_seconds: float | None = None,
) -> Path:
    """Apply final dialogue audio without re-encoding the generated video stream."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    audio_input = []
    if audio_start_seconds > 0:
        audio_input.extend(["-ss", f"{audio_start_seconds:.3f}"])
    if audio_duration_seconds is not None:
        audio_input.extend(["-t", f"{audio_duration_seconds:.3f}"])
    audio_input.extend(["-i", str(audio_path)])
    if strategy == "replace":
        command = [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            *audio_input,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-shortest",
            str(output_path),
        ]
    elif strategy == "mix":
        command = [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            *audio_input,
            "-filter_complex",
            (
                "[0:a]volume=0.25[generated];"
                "[generated][1:a]amix=inputs=2:duration=first:normalize=0[mixed]"
            ),
            "-map",
            "0:v:0",
            "-map",
            "[mixed]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-shortest",
            str(output_path),
        ]
    else:
        raise ValueError("strategy must be 'replace' or 'mix'")
    subprocess.run(command, check=True, capture_output=True)
    return output_path


def _sdk_image(types: Any, asset: MediaAsset) -> Any:
    parsed = urlparse(asset.uri)
    if parsed.scheme == "gs":
        return types.Image(gcs_uri=asset.uri, mime_type=asset.mime_type)
    if parsed.scheme in {"http", "https"}:
        return types.Image(
            image_bytes=_read_asset_bytes(asset),
            mime_type=asset.mime_type,
        )
    return types.Image.from_file(location=str(_local_path(asset.uri)))


def _read_asset_bytes(asset: MediaAsset) -> bytes:
    parsed = urlparse(asset.uri)
    if parsed.scheme in {"http", "https"}:
        response = httpx.get(asset.uri, follow_redirects=True, timeout=60)
        response.raise_for_status()
        return response.content
    if parsed.scheme == "gs":
        raise ValueError(
            f"{asset.asset_id}: GCS assets can be passed to Veo but must be downloaded "
            "before they can be used as Gemini image/Omni inline input"
        )
    return _local_path(asset.uri).read_bytes()


def _local_path(uri: str) -> Path:
    parsed = urlparse(uri)
    return Path(parsed.path if parsed.scheme == "file" else uri).expanduser().resolve()
