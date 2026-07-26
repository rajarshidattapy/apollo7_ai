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


def test_local_mode_routes_without_paid_provider_access() -> None:
    registry = CinematicProviderRegistry(
        Settings(
            database_url="postgresql+asyncpg://unused", cinematic_media_mode="local"
        )
    )

    route = registry.route_video(shot(), GenerationPurpose.PREVIEW)

    assert route.provider_id == "local_simulator"
    assert route.purpose == "preview"


def test_services_mode_reports_configuration_and_routes_veo() -> None:
    registry = CinematicProviderRegistry(
        Settings(
            database_url="postgresql+asyncpg://unused",
            cinematic_media_mode="services",
            media_service_base_url="https://media.example",
            media_service_token="service-token",
            cinematic_worker_proxy_token="secret",
        )
    )

    capabilities = {item.provider_id: item for item in registry.capabilities()}
    route = registry.route_video(shot(), GenerationPurpose.FINAL)

    assert capabilities["gpt_image_2"].configured is True
    assert capabilities["openai_director"].configured is False
    assert capabilities["veo_3_1"].configured is True
    assert capabilities["seedance_2"].configured is False
    assert route.provider_id == "veo_3_1"


def test_services_mode_fails_closed_without_worker_credentials() -> None:
    registry = CinematicProviderRegistry(
        Settings(
            database_url="postgresql+asyncpg://unused",
            cinematic_media_mode="services",
            media_service_base_url="https://media.example",
            media_service_token="service-token",
            cinematic_worker_proxy_token=None,
        )
    )

    with pytest.raises(RuntimeError, match="No configured video provider"):
        registry.route_video(shot(), GenerationPurpose.FINAL)
