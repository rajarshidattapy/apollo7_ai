from __future__ import annotations

import asyncio
import base64
import random
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence
from contextlib import ExitStack
from datetime import UTC
from pathlib import Path
from typing import Any

from .costs import Pricing, calculate_cost, parse_usage
from .imaging import normalize_generated_bytes

EventRecorder = Callable[[dict[str, Any]], Awaitable[None]]


class GenerationFailed(RuntimeError):
    def __init__(self, operation: str, public_error: dict[str, Any]):
        super().__init__(public_error.get("message", f"{operation} failed"))
        self.operation = operation
        self.public_error = public_error


def _request_id(value: Any) -> str | None:
    request_id = getattr(value, "_request_id", None) or getattr(
        value, "request_id", None
    )
    return str(request_id) if request_id else None


def _error_details(error: Exception) -> dict[str, Any]:
    body = getattr(error, "body", None)
    body = body if isinstance(body, dict) else {}
    moderation = body.get("moderation_details")
    details: dict[str, Any] = {
        "type": type(error).__name__,
        "code": getattr(error, "code", None) or body.get("code"),
        "status_code": getattr(error, "status_code", None),
        "message": "The image generation request could not be completed.",
    }
    if isinstance(moderation, dict):
        details["moderation_details"] = {
            "moderation_stage": moderation.get("moderation_stage"),
            "categories": moderation.get("categories") or [],
        }
    return details


def _retryable(error: Exception) -> bool:
    status = getattr(error, "status_code", None)
    if status == 429 or (isinstance(status, int) and status >= 500):
        return True
    return type(error).__name__ in {
        "APIConnectionError",
        "APITimeoutError",
        "RateLimitError",
        "InternalServerError",
    }


class OpenAIImageGenerator:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        attempts: int = 3,
        pricing: Pricing | None = None,
        client: Any | None = None,
        sleeper: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        if not api_key:
            raise RuntimeError("OpenAI API key is empty")
        if client is None:
            from openai import AsyncOpenAI

            # Retries are owned here so every billable attempt has its own
            # durable event. Disable the SDK's otherwise-invisible retries.
            client = AsyncOpenAI(api_key=api_key, timeout=180.0, max_retries=0)
        self.client = client
        self.model = model
        self.attempts = attempts
        self.pricing = pricing or Pricing()
        self.sleeper = sleeper

    async def edit(
        self,
        *,
        job_id: str,
        run_id: int,
        operation: str,
        angle: str | None,
        references: Sequence[Path],
        prompt: str,
        record: EventRecorder,
    ) -> bytes:
        last_error: dict[str, Any] = {
            "type": "GenerationFailed",
            "message": "The image generation request could not be completed.",
        }
        for attempt in range(1, self.attempts + 1):
            started_at = time.time()
            event_id = str(
                uuid.uuid5(
                    uuid.UUID("5ed82776-b956-48f4-82d8-72834b14882d"),
                    f"{job_id}:{operation}:{angle or ''}:{attempt}",
                )
            )
            response: Any | None = None
            try:
                with ExitStack() as stack:
                    image_files = [
                        stack.enter_context(reference.open("rb"))
                        for reference in references
                    ]
                    response = await self.client.images.edit(
                        model=self.model,
                        image=image_files,
                        prompt=prompt,
                        size="1024x1536",
                        quality="medium",
                        background="opaque",
                        output_format="png",
                    )
                encoded = response.data[0].b64_json
                if not encoded:
                    raise RuntimeError("OpenAI returned no image data")
                raw = base64.b64decode(encoded, validate=True)
                image = normalize_generated_bytes(raw)
                usage = parse_usage(getattr(response, "usage", None))
                cost = calculate_cost(usage, self.pricing)
            except Exception as error:  # noqa: BLE001 - provider/decoder boundary
                last_error = _error_details(error)
                should_retry = _retryable(error) and attempt < self.attempts
                await record(
                    {
                        "event_id": event_id,
                        "job_id": job_id,
                        "run_id": run_id,
                        "operation": operation,
                        "angle": angle,
                        "attempt": attempt,
                        "status": "retrying" if should_retry else "failed",
                        "started_at": _iso_from_epoch(started_at),
                        "finished_at": _iso_from_epoch(time.time()),
                        "latency_ms": round((time.time() - started_at) * 1000),
                        "provider": "openai",
                        "request_id": _request_id(error),
                        "model": self.model,
                        "quality": "medium",
                        "size": "1024x1536",
                        "usage": None,
                        "pricing": self.pricing.as_dict(),
                        "cost_usd": None,
                        "cost_status": "unknown",
                        "bytes": 0,
                        "error": last_error,
                    }
                )
                if not should_retry:
                    break
                delay = (2 ** (attempt - 1)) + random.uniform(0, 0.25)
                await self.sleeper(delay)
                continue

            # Keep telemetry failures outside the API retry block. Reissuing a
            # successful image request because a Delta write failed would
            # create duplicate spend.
            await record(
                {
                    "event_id": event_id,
                    "job_id": job_id,
                    "run_id": run_id,
                    "operation": operation,
                    "angle": angle,
                    "attempt": attempt,
                    "status": "succeeded",
                    "started_at": _iso_from_epoch(started_at),
                    "finished_at": _iso_from_epoch(time.time()),
                    "latency_ms": round((time.time() - started_at) * 1000),
                    "provider": "openai",
                    "request_id": _request_id(response),
                    "model": self.model,
                    "quality": "medium",
                    "size": "1024x1536",
                    "usage": usage.as_dict() if usage else None,
                    "pricing": self.pricing.as_dict(),
                    "cost_usd": cost,
                    "cost_status": (
                        "estimated_cached_split"
                        if usage and usage.cached_split_inferred
                        else "estimated_from_usage"
                        if cost is not None
                        else "unknown"
                    ),
                    "bytes": len(image),
                    "error": None,
                }
            )
            return image
        raise GenerationFailed(operation, last_error)


def local_event(
    *,
    job_id: str,
    run_id: int,
    operation: str,
    latency_ms: int,
    byte_count: int,
) -> dict[str, Any]:
    now = time.time()
    return {
        "event_id": str(
            uuid.uuid5(
                uuid.UUID("5ed82776-b956-48f4-82d8-72834b14882d"),
                f"{job_id}:{operation}:local",
            )
        ),
        "job_id": job_id,
        "run_id": run_id,
        "operation": operation,
        "angle": None,
        "attempt": 1,
        "status": "succeeded",
        "started_at": _iso_from_epoch(now - latency_ms / 1000),
        "finished_at": _iso_from_epoch(now),
        "latency_ms": latency_ms,
        "provider": "local",
        "request_id": None,
        "model": None,
        "quality": None,
        "size": "2048x1536",
        "usage": None,
        "pricing": None,
        "cost_usd": 0.0,
        "cost_status": "not_billable_by_openai",
        "bytes": byte_count,
        "error": None,
    }


def _iso_from_epoch(value: float) -> str:
    from datetime import datetime

    return datetime.fromtimestamp(value, UTC).isoformat()
