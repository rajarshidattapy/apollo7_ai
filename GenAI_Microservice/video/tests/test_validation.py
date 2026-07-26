from __future__ import annotations

import json
from pathlib import Path

import pytest

from orpheus_video.models import CreateVideoJobRequest
from orpheus_video.planning import (
    accept_enrichment,
    build_base_plan,
    invariant_projection,
)
from orpheus_video.validation import partition_duration, validate_project

FIXTURE = (
    Path(__file__).parents[1] / "examples" / "old_kind_man_request.json"
)


def request_fixture() -> CreateVideoJobRequest:
    return CreateVideoJobRequest.model_validate(
        json.loads(FIXTURE.read_text(encoding="utf-8"))
    )


def test_old_kind_man_is_five_scenes_and_seven_veo_shots() -> None:
    request = request_fixture()
    assert validate_project(request.project, request.character_bindings) == []
    plan = build_base_plan(request.project)
    assert [len(scene.shots) for scene in plan.scenes] == [1, 2, 1, 1, 2]
    assert [
        [shot.duration_seconds for shot in scene.shots]
        for scene in plan.scenes
    ] == [[6], [6, 4], [8], [6], [8, 4]]
    assert len(invariant_projection(plan)["scenes"]) == 5
    assert plan.scenes[0].dialogue == "Rahul babu?"
    assert plan.scenes[0].narration == "Passengers spilled into the terminal."


def test_duration_partition_rejects_unrepresentable_values() -> None:
    assert partition_duration(4) == [4]
    assert partition_duration(10) == [6, 4]
    assert partition_duration(12) == [8, 4]
    assert partition_duration(5) is None
    assert partition_duration(3.5) is None


def test_validation_rejects_timeline_and_character_drift() -> None:
    request = request_fixture()
    request.project["scene_prompts"][1]["start_seconds"] = 7
    request.project["scene_prompts"][0]["characters_present"].append("Unknown")
    issues = validate_project(request.project, request.character_bindings)
    assert {item.code for item in issues} >= {
        "scene_timeline_gap",
        "scene_character_unbound",
    }


def test_validation_rejects_duplicate_characters_and_unbound_dialogue() -> None:
    request = request_fixture()
    request.project["character_prompts"].append(
        {"character_id": "char_1", "name": "Rahul"}
    )
    request.project["screenplay"]["scenes"][0]["dialogue"][0][
        "character_name"
    ] = "Unknown"
    issues = validate_project(request.project, request.character_bindings)
    assert {item.code for item in issues} >= {
        "duplicate_project_character_id",
        "duplicate_project_character_name",
        "dialogue_character_unbound",
    }


def test_enrichment_can_direct_shots_but_cannot_change_story_facts() -> None:
    base = build_base_plan(request_fixture().project)
    candidate = base.model_dump(mode="json")
    candidate["scenes"][0]["shots"][0]["prompt"] += " Use restrained blocking."
    accepted = accept_enrichment(base, candidate)
    assert accepted.scenes[0].shots[0].prompt.endswith("restrained blocking.")

    candidate["scenes"][0]["shots"][0]["source_facts"] = "A different story."
    with pytest.raises(ValueError, match="locked screenplay invariants"):
        accept_enrichment(base, candidate)

    candidate = base.model_dump(mode="json")
    candidate["scenes"][0]["dialogue"] = "Changed dialogue."
    with pytest.raises(ValueError, match="locked screenplay invariants"):
        accept_enrichment(base, candidate)
