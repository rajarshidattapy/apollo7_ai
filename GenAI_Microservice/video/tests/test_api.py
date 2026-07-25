from __future__ import annotations

import copy
import json
from pathlib import Path

from fastapi.testclient import TestClient

from orpheus_video.adapters import StaticCharacterGateway
from orpheus_video.api import create_app
from orpheus_video.config import Settings
from orpheus_video.jobs import RecordingJobRunner
from orpheus_video.models import (
    AssetRecord,
    AssetVersion,
    CharacterDependency,
    CreateVideoJobRequest,
    utc_now_iso,
)
from orpheus_video.storage import WorkflowStore, sha256_bytes
from orpheus_video.workflow import VideoWorkflowService

FIXTURE = (
    Path(__file__).parents[1] / "examples" / "old_kind_man_request.json"
)


def fixture_json() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        databricks_host="https://workspace.example.com",
        volume_root=tmp_path,
        preprocessing_job_id=None,
        scene_video_job_id=None,
        assembly_job_id=None,
        character_service_url="",
        character_service_app_name="",
        openai_model="gpt-5.6",
        openai_image_model="gpt-image-2",
        transcription_model="gpt-4o-transcribe",
        gemini_video_model="veo-3.1-generate-preview",
        prompt_version="video-workflow-v1",
        openai_secret_scope="scope",
        openai_secret_key="openai",
        gemini_secret_scope="scope",
        gemini_secret_key="gemini",
        worker_proxy_token_key="worker_proxy_token",
    )


def harness(
    tmp_path: Path,
    gateway: StaticCharacterGateway | None = None,
) -> tuple[TestClient, VideoWorkflowService, RecordingJobRunner]:
    jobs = RecordingJobRunner()
    service = VideoWorkflowService(
        store=WorkflowStore(tmp_path),
        characters=gateway or StaticCharacterGateway(),
        jobs=jobs,
    )
    app = create_app(settings=settings(tmp_path), workflow=service)
    return TestClient(app), service, jobs


def test_create_poll_etag_and_idempotent_replay(tmp_path: Path) -> None:
    client, _, jobs = harness(tmp_path)
    with client:
        first = client.post(
            "/v1/video-jobs",
            json=fixture_json(),
            headers={"Idempotency-Key": "create-example"},
        )
        assert first.status_code == 202, first.text
        accepted = first.json()
        assert accepted["status"] == "accepted"
        assert accepted["character_dependencies"] == []
        assert len(jobs.submissions) == 1
        assert jobs.submissions[0]["operation"] == "preprocess"

        polled = client.get(accepted["status_url"])
        assert polled.status_code == 200
        assert polled.json()["status"] == "preprocessing"
        assert polled.headers["retry-after"] == "3"
        unchanged = client.get(
            accepted["status_url"],
            headers={"If-None-Match": polled.headers["etag"]},
        )
        assert unchanged.status_code == 304

        replay = client.post(
            "/v1/video-jobs",
            json=fixture_json(),
            headers={"Idempotency-Key": "create-example"},
        )
        assert replay.status_code == 202
        assert replay.json()["idempotent_replay"] is True
        assert replay.json()["job_id"] == accepted["job_id"]
        assert len(jobs.submissions) == 1


def test_idempotency_key_rejects_changed_payload(tmp_path: Path) -> None:
    client, _, _ = harness(tmp_path)
    with client:
        assert (
            client.post(
                "/v1/video-jobs",
                json=fixture_json(),
                headers={"Idempotency-Key": "collision"},
            ).status_code
            == 202
        )
        changed = fixture_json()
        changed["project"]["title"] = "Different"
        conflict = client.post(
            "/v1/video-jobs",
            json=changed,
            headers={"Idempotency-Key": "collision"},
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "idempotency_payload_mismatch"


def test_blocked_characters_spend_nothing_and_resume(tmp_path: Path) -> None:
    request = CreateVideoJobRequest.model_validate(fixture_json())
    first = request.character_bindings[0]
    pending = CharacterDependency(
        **first.model_dump(),
        status="running",
        ready=False,
        reason_code="character_job_not_ready",
    )
    gateway = StaticCharacterGateway(
        dependencies={first.character_job_id: pending}
    )
    client, _, jobs = harness(tmp_path, gateway)
    with client:
        created = client.post(
            "/v1/video-jobs",
            json=fixture_json(),
            headers={"Idempotency-Key": "blocked"},
        )
        assert created.status_code == 202
        assert created.json()["status"] == "blocked_characters"
        dependencies = created.json()["character_dependencies"]
        assert len(dependencies) == 1
        assert dependencies[0]["reason_code"] == "character_job_not_ready"
        assert dependencies[0]["angle_grid_url"] is None
        assert jobs.submissions == []
        job_id = created.json()["job_id"]

        still_blocked = client.post(
            f"/v1/video-jobs/{job_id}/resume",
            headers={"Idempotency-Key": "resume-1"},
        )
        assert still_blocked.json()["status"] == "blocked_characters"
        assert jobs.submissions == []

        gateway.dependencies[first.character_job_id] = CharacterDependency(
            **first.model_dump(),
            status="completed",
            ready=True,
            angle_grid_sha256="a" * 64,
            angle_grid_url="/angle-grid",
            normalized_sha256="b" * 64,
            normalized_url="/normalized",
        )
        resumed = client.post(
            f"/v1/video-jobs/{job_id}/resume",
            headers={"Idempotency-Key": "resume-2"},
        )
        assert resumed.status_code == 202
        assert resumed.json()["status"] == "preprocessing"
        assert len(jobs.submissions) == 1


def test_project_validation_has_stable_error_envelope(tmp_path: Path) -> None:
    client, _, jobs = harness(tmp_path)
    invalid = fixture_json()
    invalid["project"]["scene_prompts"][0]["duration_seconds"] = 5
    with client:
        response = client.post(
            "/v1/video-jobs",
            json=invalid,
            headers={"Idempotency-Key": "invalid"},
        )
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "project_validation_failed"
    assert body["request_id"]
    assert any(
        issue["code"] == "unsupported_scene_duration"
        for issue in body["details"]["issues"]
    )
    assert jobs.submissions == []


def test_changed_project_creates_immutable_revision(tmp_path: Path) -> None:
    client, _, _ = harness(tmp_path)
    with client:
        first = client.post(
            "/v1/video-jobs",
            json=fixture_json(),
            headers={"Idempotency-Key": "revision-1"},
        ).json()
        changed = copy.deepcopy(fixture_json())
        changed["project"]["scene_prompts"][0]["video_prompt"] += " At dusk."
        second = client.post(
            "/v1/video-jobs",
            json=changed,
            headers={"Idempotency-Key": "revision-2"},
        ).json()
    assert first["project_revision"] == 1
    assert second["project_revision"] == 2
    assert first["job_id"] != second["job_id"]


def test_provider_proxy_rejects_missing_worker_token(tmp_path: Path) -> None:
    client, _, _ = harness(tmp_path)
    with client:
        response = client.post(
            "/api/internal/providers/openai/normalize",
            json={"prompt": "Never reaches the provider"},
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "provider_proxy_access_denied"


def test_approval_requires_forwarded_actor_identity(tmp_path: Path) -> None:
    client, _, _ = harness(tmp_path)
    with client:
        response = client.post(
            "/v1/video-jobs/00000000-0000-4000-8000-000000000001/"
            "scenes/scene_1/approve",
            json={"scene_version": 1, "assets": []},
            headers={"Idempotency-Key": "missing-actor"},
        )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_failed"


def test_asset_endpoint_supports_byte_ranges(tmp_path: Path) -> None:
    client, workflow, _ = harness(tmp_path)
    with client:
        accepted = client.post(
            "/v1/video-jobs",
            json=fixture_json(),
            headers={"Idempotency-Key": "range-asset"},
        ).json()
        paths = workflow.store.locate(accepted["job_id"])
        assert paths is not None
        value = b"0123456789"
        metadata = workflow.store.save_asset(
            paths.asset_version("scene_1", "range-test", 1, ".bin"),
            value,
        )

        def add_asset(state):
            state.assets["range-test"] = AssetRecord(
                asset_id="range-test",
                scene_id="scene_1",
                kind="scene_video",
                current_version=1,
                versions=[
                    AssetVersion(
                        version=1,
                        sha256=sha256_bytes(value),
                        bytes=len(value),
                        mime_type="application/octet-stream",
                        content_url=(
                            f"/v1/video-jobs/{state.job_id}/assets/range-test"
                        ),
                        storage_path=metadata["storage_path"],
                        created_at=utc_now_iso(),
                    )
                ],
            )

        workflow.mutate_internal(accepted["job_id"], add_asset)
        partial = client.get(
            f"/v1/video-jobs/{accepted['job_id']}/assets/range-test",
            headers={"Range": "bytes=2-5"},
        )
        assert partial.status_code == 206
        assert partial.content == b"2345"
        assert partial.headers["content-range"] == "bytes 2-5/10"
        assert partial.headers["accept-ranges"] == "bytes"

        suffix = client.get(
            f"/v1/video-jobs/{accepted['job_id']}/assets/range-test",
            headers={"Range": "bytes=-3"},
        )
        assert suffix.status_code == 206
        assert suffix.content == b"789"

        invalid = client.get(
            f"/v1/video-jobs/{accepted['job_id']}/assets/range-test",
            headers={"Range": "bytes=20-30"},
        )
        assert invalid.status_code == 416
        assert invalid.headers["content-range"] == "bytes */10"
