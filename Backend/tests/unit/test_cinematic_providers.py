import pytest

from app.config import Settings
from app.domain.production import (
    GenerationPurpose,
    ShotBeat,
    ShotSpec,
)
from app.integrations.media_service.cinematic_providers import (
    CinematicProviderRegistry,
)


def shot() -> ShotSpec:
    return ShotSpec(
        entity_id="shot_001",
        sequence=1,
        scene_beat_sequence=1,
        title="Threshold",
        story_function="Establish the choice.",
        duration_seconds=6,
        character_ids=["char_protagonist"],
        location_id="loc_primary",
        action_beats=[ShotBeat(at_seconds=0, action="The keeper enters.")],
        shot_size="wide",
        camera_angle="eye level",
        lens_mm=35,
        camera_movement="locked frame",
        lighting="dawn",
        continuity_in=["empty frame"],
        continuity_out=["keeper at the beacon"],
        must=["preserve identity"],
        may_vary=["wind"],
        must_not=["no cuts"],
        prompt="A cinematic shot.",
    )


def test_non_openai_mode_fails_closed() -> None:
    registry = CinematicProviderRegistry(
        Settings(
            database_url="postgresql+asyncpg://unused",
            cinematic_media_mode="unsupported",
        )
    )

    with pytest.raises(RuntimeError, match="Only CINEMATIC_MEDIA_MODE=openai"):
        registry.route_video(shot(), GenerationPurpose.PREVIEW)


def test_openai_mode_reports_only_openai_capabilities_and_routes_sora() -> None:
    registry = CinematicProviderRegistry(
        Settings(
            database_url="postgresql+asyncpg://unused",
            cinematic_media_mode="openai",
            openai_api_key="test-key",
        )
    )

    capabilities = {item.provider_id: item for item in registry.capabilities()}
    route = registry.route_video(shot(), GenerationPurpose.FINAL)

    assert capabilities["gpt_image_2"].configured is True
    assert capabilities["openai_director"].configured is True
    assert capabilities["openai_tts"].configured is True
    assert capabilities["sora_2_pro"].configured is True
    assert set(capabilities) == {
        "openai_director",
        "gpt_image_2",
        "sora_2_pro",
        "openai_tts",
    }
    assert route.provider_id == "sora_2_pro"


def test_openai_mode_fails_closed_without_api_key() -> None:
    registry = CinematicProviderRegistry(
        Settings(
            database_url="postgresql+asyncpg://unused",
            cinematic_media_mode="openai",
            openai_api_key=None,
        )
    )

    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        registry.route_video(shot(), GenerationPurpose.FINAL)
