from __future__ import annotations

import base64
import io
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from orpheus_character.openai_images import GenerationFailed, OpenAIImageGenerator


def png_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (128, 192), "red").save(output, format="PNG")
    return output.getvalue()


class StatusError(Exception):
    def __init__(self, status_code: int, code: str = "server_error"):
        super().__init__(code)
        self.status_code = status_code
        self.code = code
        self.request_id = "req_failed"
        self.body = {"code": code}


class APITimeoutError(Exception):
    pass


class FakeImages:
    def __init__(self, values):
        self.values = list(values)
        self.calls = 0
        self.kwargs = []

    async def edit(self, **kwargs):
        self.calls += 1
        self.kwargs.append(kwargs)
        value = self.values.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def response():
    return SimpleNamespace(
        data=[SimpleNamespace(b64_json=base64.b64encode(png_bytes()).decode())],
        usage={
            "input_tokens": 20,
            "output_tokens": 30,
            "input_tokens_details": {"text_tokens": 5, "image_tokens": 15},
        },
        _request_id="req_success",
    )


@pytest.mark.asyncio
async def test_retries_transient_errors_but_records_every_attempt(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(png_bytes())
    images = FakeImages([StatusError(429, "rate_limit"), response()])
    events = []

    async def record(event):
        events.append(event)

    async def no_sleep(_):
        return None

    generator = OpenAIImageGenerator(
        api_key="test",
        model="gpt-image-2-2026-04-21",
        client=SimpleNamespace(images=images),
        sleeper=no_sleep,
    )
    value = await generator.edit(
        job_id="1596aaaf-a851-40f0-8e9c-20da7317333a",
        run_id=12,
        operation="normalize",
        angle="front",
        references=[source],
        prompt="test",
        record=record,
    )
    assert value
    assert images.calls == 2
    assert [event["status"] for event in events] == ["retrying", "succeeded"]
    assert events[-1]["cost_usd"] is not None
    assert images.kwargs[-1]["background"] == "opaque"
    assert images.kwargs[-1]["quality"] == "medium"
    assert images.kwargs[-1]["size"] == "1024x1536"
    assert "moderation" not in images.kwargs[-1]


@pytest.mark.asyncio
async def test_does_not_retry_user_or_moderation_errors(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(png_bytes())
    images = FakeImages([StatusError(400, "moderation_blocked")])
    events = []

    async def record(event):
        events.append(event)

    generator = OpenAIImageGenerator(
        api_key="test",
        model="gpt-image-2-2026-04-21",
        client=SimpleNamespace(images=images),
    )
    with pytest.raises(GenerationFailed):
        await generator.edit(
            job_id="1596aaaf-a851-40f0-8e9c-20da7317333a",
            run_id=12,
            operation="normalize",
            angle="front",
            references=[source],
            prompt="test",
            record=record,
        )
    assert images.calls == 1
    assert events[0]["status"] == "failed"


@pytest.mark.asyncio
async def test_retries_timeouts_three_times_and_marks_cost_unknown(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(png_bytes())
    images = FakeImages(
        [
            APITimeoutError("timeout"),
            APITimeoutError("timeout"),
            APITimeoutError("timeout"),
        ]
    )
    events = []

    async def record(event):
        events.append(event)

    async def no_sleep(_):
        return None

    generator = OpenAIImageGenerator(
        api_key="test",
        model="gpt-image-2-2026-04-21",
        client=SimpleNamespace(images=images),
        sleeper=no_sleep,
    )
    with pytest.raises(GenerationFailed):
        await generator.edit(
            job_id="1596aaaf-a851-40f0-8e9c-20da7317333a",
            run_id=12,
            operation="normalize",
            angle="front",
            references=[source],
            prompt="test",
            record=record,
        )
    assert images.calls == 3
    assert [event["status"] for event in events] == [
        "retrying",
        "retrying",
        "failed",
    ]
    assert all(event["cost_status"] == "unknown" for event in events)


@pytest.mark.asyncio
async def test_malformed_success_is_not_retried(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    source.write_bytes(png_bytes())
    images = FakeImages([SimpleNamespace(data=[], usage=None)])
    events = []

    async def record(event):
        events.append(event)

    generator = OpenAIImageGenerator(
        api_key="test",
        model="gpt-image-2-2026-04-21",
        client=SimpleNamespace(images=images),
    )
    with pytest.raises(GenerationFailed):
        await generator.edit(
            job_id="1596aaaf-a851-40f0-8e9c-20da7317333a",
            run_id=12,
            operation="normalize",
            angle="front",
            references=[source],
            prompt="test",
            record=record,
        )
    assert images.calls == 1
    assert events[0]["cost_status"] == "unknown"
