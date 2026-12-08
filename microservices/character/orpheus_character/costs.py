from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Pricing:
    version: str = "openai-2026-07-25"
    text_input_per_million: float = 5.0
    cached_text_input_per_million: float = 1.25
    image_input_per_million: float = 8.0
    cached_image_input_per_million: float = 2.0
    image_output_per_million: float = 30.0

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class UsageBreakdown:
    text_input_tokens: int
    cached_text_input_tokens: int
    image_input_tokens: int
    cached_image_input_tokens: int
    image_output_tokens: int
    total_tokens: int
    cached_split_inferred: bool = False

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _mapping(value: Any) -> Mapping[str, Any]:
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return value
    if hasattr(value, "model_dump"):
        dumped = value.model_dump(exclude_none=True)
        return dumped if isinstance(dumped, Mapping) else {}
    return {}


def _int(mapping: Mapping[str, Any], *keys: str) -> int:
    for key in keys:
        value = mapping.get(key)
        if value is not None:
            try:
                return max(0, int(value))
            except (TypeError, ValueError):
                continue
    return 0


def parse_usage(value: Any) -> UsageBreakdown | None:
    usage = _mapping(value)
    if not usage:
        return None

    details = _mapping(
        usage.get("input_tokens_details")
        or usage.get("input_details")
        or usage.get("input_tokens_detail")
    )
    output_details = _mapping(
        usage.get("output_tokens_details")
        or usage.get("output_details")
        or usage.get("output_tokens_detail")
    )
    cached_details = _mapping(
        details.get("cached_tokens_details") or details.get("cached_details")
    )

    text_input = _int(details, "text_tokens", "text_input_tokens")
    image_input = _int(details, "image_tokens", "image_input_tokens")
    cached_text = _int(
        details,
        "cached_text_tokens",
        "text_cached_tokens",
    ) or _int(cached_details, "text_tokens", "text_input_tokens")
    cached_image = _int(
        details,
        "cached_image_tokens",
        "image_cached_tokens",
    ) or _int(cached_details, "image_tokens", "image_input_tokens")
    cached_total = _int(details, "cached_tokens")
    inferred = False

    if cached_total and not (cached_text or cached_image):
        inferred = True
        cached_image = min(cached_total, image_input)
        cached_text = min(cached_total - cached_image, text_input)

    input_total = _int(usage, "input_tokens")
    if not (text_input or image_input) and input_total:
        image_input = input_total
        inferred = True

    output_image = _int(
        output_details,
        "image_tokens",
        "image_output_tokens",
    ) or _int(usage, "output_tokens")
    total = _int(usage, "total_tokens")
    if not total:
        total = text_input + image_input + output_image

    cached_text = min(cached_text, text_input)
    cached_image = min(cached_image, image_input)
    return UsageBreakdown(
        text_input_tokens=text_input,
        cached_text_input_tokens=cached_text,
        image_input_tokens=image_input,
        cached_image_input_tokens=cached_image,
        image_output_tokens=output_image,
        total_tokens=total,
        cached_split_inferred=inferred,
    )


def calculate_cost(usage: UsageBreakdown | None, pricing: Pricing) -> float | None:
    if usage is None:
        return None
    uncached_text = usage.text_input_tokens - usage.cached_text_input_tokens
    uncached_image = usage.image_input_tokens - usage.cached_image_input_tokens
    cost = (
        uncached_text * pricing.text_input_per_million
        + usage.cached_text_input_tokens * pricing.cached_text_input_per_million
        + uncached_image * pricing.image_input_per_million
        + usage.cached_image_input_tokens * pricing.cached_image_input_per_million
        + usage.image_output_tokens * pricing.image_output_per_million
    ) / 1_000_000
    return round(cost, 8)


def summarize_costs(events: list[dict[str, Any]]) -> dict[str, Any]:
    known = [event["cost_usd"] for event in events if event.get("cost_usd") is not None]
    unknown = sum(1 for event in events if event.get("cost_status") == "unknown")
    return {
        "openai_estimated_usd": round(sum(known), 8),
        "openai_cost_status": "partial_unknown" if unknown else "estimated_from_usage",
        "unknown_cost_events": unknown,
        "databricks_job_list_cost_usd": None,
        "databricks_cost_status": "pending_billing",
        "total_observed_usd": round(sum(known), 8),
        "currency": "USD",
    }
