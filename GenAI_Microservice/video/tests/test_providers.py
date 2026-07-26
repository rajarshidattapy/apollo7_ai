from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from orpheus_video.providers import (
    GeminiVeoProvider,
    OpenAIProvider,
    ProviderServiceError,
    _strict_object_schema,
)


class FakeResponses:
    def __init__(self) -> None:
        self.request: dict[str, Any] | None = None

    def create(self, **kwargs):
        self.request = kwargs
        report = {
            "passed": True,
            "identity_score": 0.9,
            "anchor_score": 0.9,
            "continuity_score": 0.9,
            "action_score": 0.9,
            "camera_score": 0.9,
            "dialogue_score": None,
            "overall_score": 0.9,
            "issues": [],
            "retry_prompt": None,
        }
        return type("Response", (), {"output_text": json.dumps(report)})()


class FakeClient:
    def __init__(self) -> None:
        self.responses = FakeResponses()


def assert_strict_objects(value: Any) -> None:
    if isinstance(value, dict):
        properties = value.get("properties")
        if isinstance(properties, dict):
            assert value["additionalProperties"] is False
            assert set(value["required"]) == set(properties)
        assert "default" not in value
        for child in value.values():
            assert_strict_objects(child)
    elif isinstance(value, list):
        for child in value:
            assert_strict_objects(child)


def test_strict_schema_requires_every_object_field() -> None:
    schema = {
        "type": "object",
        "properties": {
            "value": {"type": "string", "default": ""},
            "nested": {
                "type": "object",
                "properties": {"enabled": {"type": "boolean"}},
            },
        },
    }
    assert_strict_objects(_strict_object_schema(schema))


def test_critic_schema_excludes_workflow_audit_fields_and_keeps_input() -> None:
    client = FakeClient()
    provider = OpenAIProvider(
        api_key="unused",
        planner_model="critic-model",
        image_model="image-model",
        transcription_model="transcription-model",
        client=client,
    )
    bundle = {
        "scene": {"scene_id": "scene_1"},
        "anchor_data_urls": ["data:image/png;base64,AA=="],
        "frame_data_urls": ["data:image/jpeg;base64,AA=="],
    }
    result = provider.critique(bundle)
    assert result.value["passed"] is True
    assert "anchor_data_urls" in bundle
    assert "frame_data_urls" in bundle
    assert client.responses.request is not None
    schema = client.responses.request["text"]["format"]["schema"]
    assert "attempt" not in schema["properties"]
    assert "model" not in schema["properties"]
    assert "created_at" not in schema["properties"]
    assert_strict_objects(schema)


def test_gemini_developer_api_request_omits_unsupported_seed() -> None:
    class GeneratedVideo:
        def save(self, filename: str) -> None:
            Path(filename).write_bytes(b"video")

    class Models:
        request: dict[str, Any] | None = None

        def generate_videos(self, **kwargs):
            self.request = kwargs
            return SimpleNamespace(
                done=True,
                name="operation-1",
                result=SimpleNamespace(
                    generated_videos=[
                        SimpleNamespace(video=GeneratedVideo())
                    ]
                ),
            )

    models = Models()
    client = SimpleNamespace(
        models=models,
        files=SimpleNamespace(download=lambda **_: None),
    )
    provider = GeminiVeoProvider(
        api_key="unused",
        model="veo-model",
        client=client,
        poll_seconds=0,
    )

    result = provider.generate(
        prompt="prompt",
        negative_prompt="negative",
        start_image=b"start",
        end_image=b"end",
        character_images=[],
        duration_seconds=6,
        seed=1234,
    )

    assert models.request is not None
    assert models.request["config"].seed is None
    assert result.metadata == {
        "duration_seconds": 6,
        "requested_resolution": "720p",
        "requested_seed": 1234,
        "seed_applied": False,
    }


def test_gemini_access_denial_is_a_stable_provider_error() -> None:
    class AccessDenied(Exception):
        status_code = 403

    class Models:
        @staticmethod
        def generate_videos(**kwargs):
            raise AccessDenied("provider detail")

    provider = GeminiVeoProvider(
        api_key="unused",
        model="veo-model",
        client=SimpleNamespace(models=Models()),
        poll_seconds=0,
    )

    try:
        provider.generate(
            prompt="prompt",
            negative_prompt="negative",
            start_image=b"start",
            end_image=None,
            character_images=[],
            duration_seconds=6,
            seed=1234,
        )
    except ProviderServiceError as error:
        assert error.code == "gemini_access_denied"
        assert error.status_code == 403
        assert error.retryable is False
    else:
        raise AssertionError("Expected ProviderServiceError")


def test_gemini_poll_access_denial_is_a_stable_provider_error() -> None:
    class AccessDenied(Exception):
        code = 403

    class Models:
        @staticmethod
        def generate_videos(**kwargs):
            return SimpleNamespace(done=False)

    class Operations:
        @staticmethod
        def get(operation):
            raise AccessDenied("provider detail")

    provider = GeminiVeoProvider(
        api_key="unused",
        model="veo-model",
        client=SimpleNamespace(models=Models(), operations=Operations()),
        poll_seconds=0,
    )

    try:
        provider.generate(
            prompt="prompt",
            negative_prompt="negative",
            start_image=b"start",
            end_image=None,
            character_images=[],
            duration_seconds=6,
            seed=1234,
        )
    except ProviderServiceError as error:
        assert error.code == "gemini_access_denied"
        assert error.status_code == 403
        assert error.retryable is False
    else:
        raise AssertionError("Expected ProviderServiceError")
