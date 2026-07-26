from __future__ import annotations

from orpheus_character.costs import (
    Pricing,
    calculate_cost,
    parse_usage,
    summarize_costs,
)


def test_cost_uses_modality_and_cached_rates() -> None:
    usage = parse_usage(
        {
            "input_tokens": 300,
            "output_tokens": 300,
            "total_tokens": 600,
            "input_tokens_details": {
                "text_tokens": 100,
                "image_tokens": 200,
                "cached_tokens_details": {
                    "text_tokens": 20,
                    "image_tokens": 50,
                },
            },
        }
    )
    assert usage is not None
    expected = (80 * 5.0 + 20 * 1.25 + 150 * 8.0 + 50 * 2.0 + 300 * 30.0) / 1_000_000
    assert calculate_cost(usage, Pricing()) == round(expected, 8)


def test_missing_usage_remains_unknown() -> None:
    assert parse_usage(None) is None
    assert calculate_cost(None, Pricing()) is None
    summary = summarize_costs(
        [
            {"cost_usd": 0.12, "cost_status": "estimated_from_usage"},
            {"cost_usd": None, "cost_status": "unknown"},
        ]
    )
    assert summary["openai_estimated_usd"] == 0.12
    assert summary["unknown_cost_events"] == 1
    assert summary["openai_cost_status"] == "partial_unknown"
