import json
from uuid import uuid4

import httpx
import pytest

from app.config import Settings
from app.domain.production import (
    CharacterSpec,
    CinematicProjectCreate,
    GenerationPurpose,
    ShotBeat,
    ShotSpec,
)
from app.integrations.media_service.cinematic_video_service import (
    CinematicVideoServiceClient,
    CinematicVideoServiceCompiler,
    ProviderTrim,
    VideoServicePackage,
    partition_provider_duration,
    provider_duration,
)
from app.services.cinematic_service import CinematicProductionService

STORY = (
    "At dawn, a signal keeper discovers the final beacon is failing. "
    "She crosses the abandoned station with its worn ignition key while a storm "
    "closes over the valley. At the tower she must choose between escaping safely "
    "and relighting the beacon for strangers. She turns the key, the light returns, "
    "and the storm reveals a path home."
)


def package(*, character_ready: bool):
    create = CinematicProjectCreate(
        title="The Last Signal",
        story=STORY,
        target_duration_seconds=45,
    )
    brief = CinematicProductionService._draft_brief(create)
    script = CinematicProductionService._draft_script(
        brief.model_dump(mode="json"),
        STORY,
    )
    world = CinematicProductionService._draft_world()
    if character_ready:
        world.character.provider_job_id = str(uuid4())
        world.character.reference_status = "approved"
    shots = [
        ShotSpec(
            entity_id=f"shot_{index:03d}",
            sequence=index,
            scene_beat_sequence=beat.sequence,
            title=beat.title,
            story_function=beat.story_function,
            duration_seconds=beat.duration_seconds,
            character_ids=["char_protagonist"],
            location_id="loc_primary",
            prop_ids=["prop_story_token"],
            action_beats=[
                ShotBeat(at_seconds=0, action=beat.action),
                ShotBeat(
                    at_seconds=beat.duration_seconds - 0.5,
                    action="Hold the reaction.",
                ),
            ],
            shot_size="wide",
            camera_angle="eye level",
            lens_mm=35,
            camera_movement="locked frame",
            lighting="motivated dawn",
            continuity_in=["screen direction left to right"],
            continuity_out=["story token remains in the right hand"],
            must=["preserve identity"],
            may_vary=["wind"],
            must_not=["no extra people", "no text"],
            prompt=f"Cinematic shot {index}.",
        )
        for index, beat in enumerate(script.beats, start=1)
    ]
    return CinematicVideoServiceCompiler(
        Settings(
            database_url="postgresql+asyncpg://unused",
            cinematic_media_mode="openai",
            openai_api_key="test-key",
        )
    ).compile(
        project_id=uuid4(),
        title=create.title,
        script=script,
        characters=[world.character],
        locations=[world.location],
        props=[world.prop],
        reference_assets=[
            {"entity_id": "loc_primary", "sha256": "location-sha"},
            {"entity_id": "prop_story_token", "sha256": "prop-sha"},
        ],
        visual_bible=world.visual_bible,
        shots=shots,
    )


@pytest.mark.parametrize(
    ("target", "generated", "segments"),
    [
        (4, 4, [4]),
        (6, 8, [8]),
        (8, 8, [8]),
        (9, 12, [12]),
        (12, 12, [12]),
    ],
)
def test_provider_duration_compiles_to_exact_sora_segments(
    target: float,
    generated: int,
    segments: list[int],
) -> None:
    assert provider_duration(target) == generated
    assert partition_provider_duration(generated) == segments


def test_openai_compiler_needs_no_character_microservice_job() -> None:
    value = package(character_ready=False)

    assert value.ready is True
    assert value.blockers == []
    assert value.target_duration_seconds == 45
    assert value.generation_duration_seconds == 60
    assert all(item.generated_duration_seconds == 12 for item in value.trim_plan)
    assert all(item.trim_tail_seconds == 3 for item in value.trim_plan)
    assert value.request["project"]["total_frames"] == 60 * 24
    assert len(value.request["project"]["location_bible"]) == 1
    assert len(value.request["project"]["prop_bible"]) == 1
    assert value.request["project"]["scene_prompts"][0]["reference_asset_ids"] == [
        "loc_primary",
        "prop_story_token",
    ]


@pytest.mark.asyncio
async def test_video_service_client_submits_compiled_contract_with_auth() -> None:
    value = package(character_ready=True)

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/video-jobs"
        assert request.headers["Authorization"] == "Bearer service-token"
        assert request.headers["Idempotency-Key"] == "project:storyboard:1"
        body = json.loads(request.content)
        assert body["project"]["total_duration_seconds"] == 60
        assert len(body["character_bindings"]) == 1
        return httpx.Response(
            202,
            json={
                "job_id": "video-job-1",
                "status_url": "/v1/video-jobs/video-job-1",
            },
        )

    client = CinematicVideoServiceClient(
        Settings(
            database_url="postgresql+asyncpg://unused",
            cinematic_media_mode="services",
            media_service_base_url="https://video.example",
            media_service_token="service-token",
        ),
        transport=httpx.MockTransport(handler),
    )
    response = await client.create_job(
        value,
        idempotency_key="project:storyboard:1",
    )

    assert response["job_id"] == "video-job-1"


@pytest.mark.asyncio
async def test_openai_video_client_submits_polls_and_downloads_sora() -> None:
    clip = b"openai-mp4"

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-openai-key"
        if request.method == "POST":
            assert request.url.path == "/v1/videos"
            assert b'name="model"' in request.content
            assert b"sora-2-pro" in request.content
            return httpx.Response(
                200,
                json={"id": "video_123", "status": "queued"},
            )
        if request.url.path.endswith("/content"):
            return httpx.Response(
                200,
                content=clip,
                headers={"content-type": "video/mp4"},
            )
        return httpx.Response(
            200,
            json={"id": "video_123", "status": "completed", "progress": 100},
        )

    runtime = Settings(
        database_url="postgresql+asyncpg://unused",
        cinematic_media_mode="openai",
        openai_api_key="test-openai-key",
    )
    client = CinematicVideoServiceClient(
        runtime,
        transport=httpx.MockTransport(handler),
    )
    value = VideoServicePackage(
        provider_id="sora_2_pro",
        ready=True,
        request={
            "project": {
                "scene_prompts": [
                    {
                        "scene_id": "shot_001",
                        "sequence_number": 1,
                        "video_prompt": "A lighthouse at dawn.",
                        "negative_prompt": "text",
                    }
                ]
            }
        },
        trim_plan=[
            ProviderTrim(
                shot_id="shot_001",
                target_duration_seconds=4,
                generated_duration_seconds=4,
                provider_segments=[4],
                trim_tail_seconds=0,
            )
        ],
        target_duration_seconds=4,
        generation_duration_seconds=4,
    )

    accepted = await client.create_job(value, idempotency_key="ignored")
    state = await client.status(
        accepted["job_id"],
        openai_videos=accepted["openai_videos"],
    )
    content, mime = await client.asset(
        job_id=accepted["job_id"],
        asset_id="openai-master",
        openai_videos=state["openai_videos"],
    )

    assert state["status"] == "completed"
    assert content == clip
    assert mime == "video/mp4"


def test_generation_purpose_enum_remains_compatible_with_service_tasks() -> None:
    assert GenerationPurpose.FINAL.value == "final"
    assert CharacterSpec.model_fields["provider_job_id"].default is None
