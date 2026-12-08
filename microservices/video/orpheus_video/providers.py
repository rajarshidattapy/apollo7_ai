from __future__ import annotations

import base64
import io
import json
import tempfile
import time
from typing import Any

from .models import CriticReport, NormalizedProjectPlan
from .ports import GeneratedImage, GeneratedVideo, StructuredResult


class ProviderServiceError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        status_code: int,
        retryable: bool,
    ):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.retryable = retryable


def _strict_object_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Make a Pydantic schema acceptable to strict Structured Outputs."""

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            value.pop("default", None)
            properties = value.get("properties")
            if isinstance(properties, dict):
                value["additionalProperties"] = False
                value["required"] = list(properties)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(schema)
    return schema


class OpenAIProvider:
    """OpenAI planner, image, critic, and transcription adapter."""

    def __init__(
        self,
        *,
        api_key: str,
        planner_model: str,
        image_model: str,
        transcription_model: str,
        client: Any | None = None,
    ):
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=api_key)
        self.client = client
        self.planner_model = planner_model
        self.image_model = image_model
        self.transcription_model = transcription_model

    def _structured(
        self,
        *,
        prompt: Any,
        schema_name: str,
        schema: dict[str, Any],
    ) -> StructuredResult:
        response = self.client.responses.create(
            model=self.planner_model,
            input=prompt,
            text={
                "format": {
                    "type": "json_schema",
                    "name": schema_name,
                    "strict": True,
                    "schema": schema,
                }
            },
        )
        text = getattr(response, "output_text", "")
        if not text:
            raise RuntimeError("OpenAI returned no structured output")
        usage = (
            response.usage.model_dump(mode="json")
            if getattr(response, "usage", None)
            else None
        )
        return StructuredResult(
            value=json.loads(text),
            request_id=getattr(response, "_request_id", None),
            usage=usage,
            model=self.planner_model,
        )

    def normalize(self, prompt: str) -> StructuredResult:
        return self._structured(
            prompt=prompt,
            schema_name="normalized_project_plan",
            schema=_strict_object_schema(
                NormalizedProjectPlan.model_json_schema()
            ),
        )

    def critique(self, bundle: dict[str, Any]) -> StructuredResult:
        evidence = dict(bundle)
        frame_urls = list(evidence.pop("frame_data_urls", []))
        anchor_urls = list(evidence.pop("anchor_data_urls", []))
        prompt = (
            "Review this generated scene against its approved anchors and shot "
            "specification. Return a strict critic report. A pass requires no "
            "critical issue and high identity, anchor, continuity, action, camera, "
            "and dialogue fidelity. Timestamp every issue and provide an additive "
            "retry prompt.\n\n"
            f"EVIDENCE:\n{json.dumps(evidence, ensure_ascii=False)}"
        )
        content: list[dict[str, Any]] = [
            {"type": "input_text", "text": prompt}
        ]
        for url in [*anchor_urls, *frame_urls]:
            content.append(
                {"type": "input_image", "image_url": url, "detail": "high"}
            )
        schema = CriticReport.model_json_schema()
        # These fields are workflow-owned audit metadata, not model output.
        # Remove them from the provider schema and add them after the response.
        for field in ("attempt", "model", "created_at"):
            schema["properties"].pop(field, None)
            if field in schema.get("required", []):
                schema["required"].remove(field)
        schema = _strict_object_schema(schema)
        return self._structured(
            prompt=[{"role": "user", "content": content}],
            schema_name="video_critic_report",
            schema=schema,
        )

    def generate(
        self,
        *,
        prompt: str,
        references: list[bytes],
    ) -> GeneratedImage:
        if references:
            handles: list[io.BytesIO] = []
            for index, value in enumerate(references):
                handle = io.BytesIO(value)
                handle.name = f"reference-{index}.png"
                handles.append(handle)
            response = self.client.images.edit(
                model=self.image_model,
                image=handles,
                prompt=prompt,
                size="2048x1152",
                quality="high",
                output_format="png",
            )
        else:
            response = self.client.images.generate(
                model=self.image_model,
                prompt=prompt,
                size="2048x1152",
                quality="high",
                output_format="png",
            )
        item = response.data[0]
        value = base64.b64decode(item.b64_json)
        usage = (
            response.usage.model_dump(mode="json")
            if getattr(response, "usage", None)
            else None
        )
        return GeneratedImage(
            value=value,
            request_id=getattr(response, "_request_id", None),
            usage=usage,
            model=self.image_model,
            revised_prompt=getattr(item, "revised_prompt", None),
        )

    def transcribe(self, audio_path: str) -> str:
        with open(audio_path, "rb") as handle:
            response = self.client.audio.transcriptions.create(
                model=self.transcription_model,
                file=handle,
            )
        return str(response.text)


class GeminiVeoProvider:
    """Google Gen AI SDK adapter for anchor-controlled Veo generation."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        client: Any | None = None,
        poll_seconds: float = 10.0,
    ):
        if client is None:
            from google import genai

            client = genai.Client(api_key=api_key)
        self.client = client
        self.model = model
        self.poll_seconds = poll_seconds

    @staticmethod
    def _raise_provider_error(error: Exception) -> None:
        raw_status = getattr(error, "status_code", None)
        if raw_status is None:
            raw_status = getattr(error, "code", 0)
        try:
            status_code = int(raw_status or 0)
        except (TypeError, ValueError):
            status_code = 0
        if status_code in {401, 403}:
            raise ProviderServiceError(
                "gemini_access_denied",
                "The configured Gemini project does not have Veo access.",
                status_code=403,
                retryable=False,
            ) from error
        if status_code == 429 or status_code >= 500:
            raise ProviderServiceError(
                "gemini_temporarily_unavailable",
                "Gemini video generation is temporarily unavailable.",
                status_code=503,
                retryable=True,
            ) from error
        raise error

    def generate(
        self,
        *,
        prompt: str,
        negative_prompt: str,
        start_image: bytes,
        end_image: bytes | None,
        character_images: list[bytes],
        duration_seconds: int,
        seed: int,
    ) -> GeneratedVideo:
        from google.genai import types

        config: dict[str, Any] = {
            "aspect_ratio": "16:9",
            # Gemini currently limits native 1080p to 8-second generations.
            # Shorter clips are normalized and upscaled to the project profile.
            "resolution": "1080p" if duration_seconds == 8 else "720p",
            "duration_seconds": duration_seconds,
            "number_of_videos": 1,
            "negative_prompt": negative_prompt,
            "person_generation": "allow_adult",
        }
        # The Gemini Developer API rejects `seed`; it is available only on
        # Vertex AI. Keep the derived value in artifact metadata so a future
        # Vertex-backed adapter can apply it without changing workflow state.
        if end_image is not None:
            config["last_frame"] = types.Image(
                image_bytes=end_image, mime_type="image/png"
            )
        elif duration_seconds == 8 and character_images:
            # Reference-image mode currently requires eight seconds and is used
            # only when the shot is not also constrained by a final anchor.
            config["reference_images"] = [
                types.VideoGenerationReferenceImage(
                    image=types.Image(image_bytes=value, mime_type="image/png"),
                    reference_type="asset",
                )
                for value in character_images[:3]
            ]
        try:
            operation = self.client.models.generate_videos(
                model=self.model,
                prompt=prompt,
                image=types.Image(
                    image_bytes=start_image, mime_type="image/png"
                ),
                config=types.GenerateVideosConfig(**config),
            )
            while not operation.done:
                time.sleep(self.poll_seconds)
                operation = self.client.operations.get(operation)
            generated = operation.result.generated_videos[0].video
            with tempfile.NamedTemporaryFile(suffix=".mp4") as handle:
                self.client.files.download(file=generated)
                generated.save(handle.name)
                handle.seek(0)
                return GeneratedVideo(
                    value=handle.read(),
                    request_id=str(
                        getattr(operation, "name", None)
                        or getattr(operation, "id", None)
                        or ""
                    )
                    or None,
                    model=self.model,
                    metadata={
                        "duration_seconds": duration_seconds,
                        "requested_resolution": config["resolution"],
                        "requested_seed": seed,
                        "seed_applied": False,
                    },
                )
        except ProviderServiceError:
            raise
        except Exception as error:
            self._raise_provider_error(error)


class OpenAISoraProvider:
    """OpenAI Videos API adapter for Sora 2 cinematic generation.

    The Videos API supports a first-frame reference but not an explicit final
    frame. The workflow still preserves the approved final frame and evaluates
    it in the critic after generation.
    """

    provider_name = "openai"
    supported_durations = (4, 8, 12, 16, 20)
    shutdown_date = "2026-09-24"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "sora-2-pro",
        size: str = "1920x1080",
        client: Any | None = None,
        poll_seconds: float = 10.0,
        timeout_seconds: int = 1800,
        use_input_reference: bool = False,
    ):
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=api_key)
        if size in {"1920x1080", "1080x1920"} and model != "sora-2-pro":
            raise ValueError("1080p Sora video requires sora-2-pro")
        self.client = client
        self.model = model
        self.size = size
        self.poll_seconds = poll_seconds
        self.timeout_seconds = timeout_seconds
        self.use_input_reference = use_input_reference

    @classmethod
    def provider_duration(cls, duration_seconds: int) -> int:
        for candidate in cls.supported_durations:
            if duration_seconds <= candidate:
                return candidate
        raise ValueError("Sora shots cannot exceed 20 seconds")

    @staticmethod
    def _error_message(error: Exception) -> str:
        body = getattr(error, "body", None)
        if isinstance(body, dict):
            detail = body.get("error", body)
            if isinstance(detail, dict) and detail.get("message"):
                return str(detail["message"])
        return str(error) or type(error).__name__

    @classmethod
    def _raise_provider_error(cls, error: Exception) -> None:
        raw_status = getattr(error, "status_code", None)
        try:
            status_code = int(raw_status or 0)
        except (TypeError, ValueError):
            status_code = 0
        message = cls._error_message(error)
        if status_code in {401, 403}:
            raise ProviderServiceError(
                "sora_access_denied",
                "The configured OpenAI project does not have Sora video access.",
                status_code=403,
                retryable=False,
            ) from error
        if status_code == 400:
            raise ProviderServiceError(
                "sora_request_rejected",
                message,
                status_code=422,
                retryable=False,
            ) from error
        if status_code == 429 or status_code >= 500 or status_code == 0:
            raise ProviderServiceError(
                "sora_temporarily_unavailable",
                "Sora video generation is temporarily unavailable.",
                status_code=503,
                retryable=True,
            ) from error
        raise error

    @staticmethod
    def _content_bytes(content: Any) -> bytes:
        reader = getattr(content, "read", None)
        if callable(reader):
            value = reader()
            if isinstance(value, bytes):
                return value
        raw = getattr(content, "content", None)
        if isinstance(raw, bytes):
            return raw
        with tempfile.NamedTemporaryFile(suffix=".mp4") as handle:
            writer = getattr(content, "write_to_file", None)
            if not callable(writer):
                raise RuntimeError("Sora returned an unsupported video response")
            writer(handle.name)
            handle.seek(0)
            return handle.read()

    def _sized_reference(self, value: bytes) -> io.BytesIO:
        from PIL import Image, ImageOps

        width, height = (int(item) for item in self.size.split("x", 1))
        with Image.open(io.BytesIO(value)) as source:
            normalized = ImageOps.pad(
                source.convert("RGB"),
                (width, height),
                method=Image.Resampling.LANCZOS,
                color=(0, 0, 0),
            )
        output = io.BytesIO()
        normalized.save(output, format="PNG")
        output.seek(0)
        output.name = "approved-start-frame.png"
        return output

    def generate(
        self,
        *,
        prompt: str,
        negative_prompt: str,
        start_image: bytes,
        end_image: bytes | None,
        character_images: list[bytes],
        duration_seconds: int,
        seed: int,
    ) -> GeneratedVideo:
        generated_duration = self.provider_duration(duration_seconds)
        full_prompt = prompt
        if negative_prompt.strip():
            full_prompt += (
                "\n\nAvoid all of the following: "
                f"{negative_prompt.strip()}."
            )
        reference = (
            self._sized_reference(start_image)
            if self.use_input_reference
            else None
        )
        try:
            request: dict[str, Any] = {
                "model": self.model,
                "prompt": full_prompt,
                "size": self.size,
                "seconds": str(generated_duration),
            }
            if self.use_input_reference:
                request["input_reference"] = reference
            video = self.client.videos.create(
                **request,
            )
            started = time.monotonic()
            while getattr(video, "status", "") in {"queued", "in_progress"}:
                if time.monotonic() - started > self.timeout_seconds:
                    raise ProviderServiceError(
                        "sora_generation_timeout",
                        "Sora did not finish before the provider timeout.",
                        status_code=503,
                        retryable=True,
                    )
                time.sleep(self.poll_seconds)
                video = self.client.videos.retrieve(video.id)
            if getattr(video, "status", "") != "completed":
                error = getattr(video, "error", None)
                message = getattr(error, "message", None)
                raise ProviderServiceError(
                    "sora_generation_failed",
                    str(message or "Sora video generation failed."),
                    status_code=422,
                    retryable=False,
                )
            content = self.client.videos.download_content(
                video.id, variant="video"
            )
            return GeneratedVideo(
                value=self._content_bytes(content),
                request_id=str(video.id),
                model=str(getattr(video, "model", None) or self.model),
                metadata={
                    "requested_duration_seconds": duration_seconds,
                    "generated_duration_seconds": generated_duration,
                    "requested_size": self.size,
                    "requested_seed": seed,
                    "seed_applied": False,
                    "start_frame_applied": self.use_input_reference,
                    "end_frame_applied": False,
                    "character_references_applied": 0,
                    "ignored_character_reference_count": len(character_images),
                    "videos_api_shutdown_date": self.shutdown_date,
                    "approved_end_frame_available_to_critic": (
                        end_image is not None
                    ),
                },
            )
        except ProviderServiceError:
            raise
        except Exception as error:
            self._raise_provider_error(error)


class DeterministicPlanner:
    """Test/local planner that returns supplied plans and configurable reports."""

    def __init__(
        self,
        *,
        normalized: dict[str, Any] | None = None,
        reports: list[dict[str, Any]] | None = None,
    ):
        self.normalized = normalized
        self.reports = reports or []
        self.critique_calls = 0

    def normalize(self, prompt: str) -> dict[str, Any]:
        if self.normalized is None:
            raise RuntimeError("No deterministic normalized plan configured")
        return self.normalized

    def critique(self, bundle: dict[str, Any]) -> dict[str, Any]:
        if not self.reports:
            raise RuntimeError("No deterministic critic report configured")
        index = min(self.critique_calls, len(self.reports) - 1)
        self.critique_calls += 1
        return self.reports[index]


class StaticImageGenerator:
    def __init__(self, value: bytes):
        self.value = value
        self.calls: list[dict[str, Any]] = []

    def generate(
        self, *, prompt: str, references: list[bytes]
    ) -> GeneratedImage:
        self.calls.append({"prompt": prompt, "references": len(references)})
        return GeneratedImage(
            value=self.value,
            request_id="local-image",
            usage=None,
            model="static-image",
        )


class StaticVideoGenerator:
    provider_name = "gemini"

    def __init__(self, value: bytes):
        self.value = value
        self.calls: list[dict[str, Any]] = []

    def generate(self, **kwargs: Any) -> GeneratedVideo:
        self.calls.append(kwargs)
        return GeneratedVideo(
            value=self.value,
            request_id="local-video",
            model="static-video",
        )
