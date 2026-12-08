import pytest
from app.agents.cinematic_director import CinematicDirector
from app.domain.production import (
    CinematicProjectCreate,
    CinematicScript,
    CreativeBrief,
)
from app.services.cinematic_service import CinematicProductionService
from pydantic import ValidationError

STORY = (
    "At dawn, a signal keeper discovers the final beacon is failing. "
    "She crosses an abandoned station carrying its worn ignition key. "
    "At the tower she must choose between escaping safely and relighting "
    "the beacon for strangers. She turns the key and reveals a path home."
)


def test_cinematic_create_contract_locks_initial_format() -> None:
    request = CinematicProjectCreate(title="The Last Signal", story=STORY)

    assert request.aspect_ratio == "16:9"
    assert request.output_resolution == "1080p"
    assert request.target_duration_seconds == 45
    assert request.autopilot_mode == "supervised"


@pytest.mark.parametrize("duration", [29, 61])
def test_cinematic_create_rejects_out_of_scope_duration(duration: int) -> None:
    with pytest.raises(ValidationError):
        CinematicProjectCreate(
            title="The Last Signal",
            story=STORY,
            target_duration_seconds=duration,
        )


def test_draft_script_produces_timed_five_shot_structure() -> None:
    request = CinematicProjectCreate(
        title="The Last Signal",
        story=STORY,
        target_duration_seconds=30,
    )
    brief = CinematicProductionService._draft_brief(request)
    script = CinematicProductionService._draft_script(
        brief.model_dump(mode="json"),
        STORY,
    )

    assert isinstance(brief, CreativeBrief)
    assert isinstance(script, CinematicScript)
    assert len(script.beats) == 5
    assert sum(beat.duration_seconds for beat in script.beats) == 30
    assert all(beat.duration_seconds <= 12 for beat in script.beats)
    assert script.continuity_facts


def test_world_id_normalization_preserves_valid_stable_ids() -> None:
    world = CinematicProductionService._draft_world()

    CinematicDirector._normalize_world_ids(world)

    assert world.character.entity_id == "char_protagonist"
    assert world.location.entity_id == "loc_primary"
    assert world.prop.entity_id == "prop_story_token"


def test_compiled_shot_prompt_has_reference_roles_and_rules() -> None:
    request = CinematicProjectCreate(title="The Last Signal", story=STORY)
    brief = CinematicProductionService._draft_brief(request)
    script = CinematicProductionService._draft_script(
        brief.model_dump(mode="json"),
        STORY,
    )

    prompt = CinematicProductionService._compile_shot_prompt(
        script.beats[0],
        "wide",
        "eye level",
        35,
        "locked frame",
    )

    assert "@protagonist" in prompt
    assert "@location" in prompt
    assert "Technical look:" in prompt
    assert "SHOT 01" in prompt
    assert "RULES:" in prompt
    assert "No text" in prompt
