from __future__ import annotations

import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from orpheus_character.api import create_app
from orpheus_character.config import Settings
from orpheus_character.databricks_jobs import RunSnapshot
from orpheus_character.storage import VolumeStore, asset_metadata, atomic_write_json


def png_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (80, 120), "purple").save(output, format="PNG")
    return output.getvalue()


class FakeJobs:
    def __init__(self):
        self.submissions = []
        self.snapshot = RunSnapshot(9001, "QUEUED", "", "")

    def submit(self, job_id, parameters, *, idempotency_token):
        self.submissions.append((job_id, parameters, idempotency_token))
        return 9001

    def get_run(self, run_id):
        return self.snapshot


class RecoveringJobs(FakeJobs):
    def __init__(self):
        super().__init__()
        self.available = False
        self.attempted_tokens = []

    def submit(self, job_id, parameters, *, idempotency_token):
        self.attempted_tokens.append(idempotency_token)
        if not self.available:
            raise TimeoutError("submission response unavailable")
        return super().submit(
            job_id,
            parameters,
            idempotency_token=idempotency_token,
        )


class LocalVolumeStore(VolumeStore):
    def files_api_url(self, databricks_host: str, volume_path: Path) -> str:
        return (
            f"{databricks_host.rstrip('/')}/api/2.0/fs/files"
            f"/Volumes/test/{volume_path.name}"
        )


def settings(tmp_path: Path) -> Settings:
    return Settings(
        app_env="test",
        databricks_host="https://workspace.example.com",
        generation_job_id=77,
        warehouse_id="warehouse",
        volume_root=tmp_path,
        jobs_table="catalog.schema.character_jobs",
        events_table="catalog.schema.character_generation_events",
        databricks_costs_table="catalog.schema.character_databricks_costs",
        model="gpt-image-2-2026-04-21",
        prompt_version="character-v1",
        secret_scope="scope",
        secret_key="key",
    )


def local_settings(tmp_path: Path) -> Settings:
    value = settings(tmp_path)
    return Settings(
        **{
            **value.__dict__,
            "app_env": "local",
            "generation_job_id": None,
        }
    )


def test_local_mode_submits_without_lakeflow_job_id(tmp_path: Path) -> None:
    fake_jobs = FakeJobs()
    app = create_app(
        settings=local_settings(tmp_path),
        store=VolumeStore(tmp_path),
        jobs=fake_jobs,
    )
    with TestClient(app) as client:
        health = client.get("/health").json()
        assert health["execution_backend"] == "local"
        assert health["generation_job_configured"] is True

        response = client.post(
            "/v1/character-jobs",
            files={"image": ("character.png", png_bytes(), "image/png")},
        )
        assert response.status_code == 202
        assert fake_jobs.submissions[0][0] == 0


def test_create_idempotent_poll_complete_and_delete(tmp_path: Path) -> None:
    fake_jobs = FakeJobs()
    store = LocalVolumeStore(tmp_path)
    app = create_app(settings=settings(tmp_path), store=store, jobs=fake_jobs)
    with TestClient(app) as client:
        first = client.post(
            "/v1/character-jobs",
            files={"image": ("character.png", png_bytes(), "image/png")},
            headers={"Idempotency-Key": "same-request"},
        )
        assert first.status_code == 202, first.text
        accepted = first.json()
        assert accepted["run_id"] == 9001
        assert fake_jobs.submissions[0][2] == accepted["job_id"]

        replay = client.post(
            "/v1/character-jobs",
            files={"image": ("character.png", png_bytes(), "image/png")},
            headers={"Idempotency-Key": "same-request"},
        )
        assert replay.status_code == 202
        assert replay.json()["idempotent_replay"] is True
        assert len(fake_jobs.submissions) == 1

        queued = client.get(accepted["status_url"])
        assert queued.status_code == 200
        assert queued.json()["status"] == "queued"
        assert queued.json()["assets"] is None

        paths = store.locate(accepted["job_id"])
        assert paths is not None
        paths.normalized.parent.mkdir(parents=True, exist_ok=True)
        paths.normalized.write_bytes(png_bytes())
        paths.grid.write_bytes(png_bytes())
        fake_jobs.snapshot = RunSnapshot(9001, "TERMINATED", "SUCCESS", "")
        costs = {
            "openai_estimated_usd": 0.32,
            "openai_cost_status": "estimated_from_usage",
            "unknown_cost_events": 0,
            "databricks_job_list_cost_usd": None,
            "databricks_cost_status": "pending_billing",
            "total_observed_usd": 0.32,
            "currency": "USD",
        }
        atomic_write_json(
            paths.manifest,
            {
                "job_id": accepted["job_id"],
                "run_id": 9001,
                "status": "completed",
                "stage": "completed",
                "created_at": queued.json()["created_at"],
                "updated_at": queued.json()["updated_at"],
                "missing_angles": [],
                "assets": {
                    "source": asset_metadata(paths.source),
                    "normalized": asset_metadata(paths.normalized),
                    "angle_grid": asset_metadata(paths.grid),
                },
                "events": [],
                "costs": costs,
                "error": None,
            },
        )

        fake_jobs.snapshot = RunSnapshot(9001, "RUNNING", "", "")
        still_running = client.get(accepted["status_url"])
        assert still_running.json()["status"] == "running"
        assert still_running.json()["assets"] is None

        fake_jobs.snapshot = RunSnapshot(9001, "TERMINATED", "SUCCESS", "")
        completed = client.get(accepted["status_url"])
        assert completed.json()["status"] == "completed"
        source_link = completed.json()["assets"]["source"]
        assert source_link["volume_uri"].endswith("/source/source.png")
        assert source_link["files_api_url"].startswith(
            "https://workspace.example.com/api/2.0/fs/files/"
        )
        assert source_link["service_api_url"].endswith(
            f"/v1/character-jobs/{accepted['job_id']}/assets/source"
        )
        service_asset = client.get(source_link["service_api_url"])
        assert service_asset.status_code == 200
        assert service_asset.content == paths.source.read_bytes()

        cost_response = client.get(accepted["costs_url"])
        assert cost_response.json()["summary"]["openai_estimated_usd"] == 0.32

        deleted = client.delete(accepted["status_url"])
        assert deleted.status_code == 200
        assert deleted.json()["status"] == "deleted"
        assert not paths.root.exists()
        assert client.get(accepted["status_url"]).json()["status"] == "deleted"


def test_idempotency_key_rejects_a_different_payload(tmp_path: Path) -> None:
    fake_jobs = FakeJobs()
    app = create_app(
        settings=settings(tmp_path),
        store=VolumeStore(tmp_path),
        jobs=fake_jobs,
    )
    with TestClient(app) as client:
        response = client.post(
            "/v1/character-jobs",
            files={"image": ("first.png", png_bytes(), "image/png")},
            headers={"Idempotency-Key": "collision"},
        )
        assert response.status_code == 202
        other = io.BytesIO()
        Image.new("RGB", (80, 120), "green").save(other, format="PNG")
        conflict = client.post(
            "/v1/character-jobs",
            files={"image": ("second.png", other.getvalue(), "image/png")},
            headers={"Idempotency-Key": "collision"},
        )
        assert conflict.status_code == 409
        assert conflict.json()["detail"]["code"] == "idempotency_payload_mismatch"


def test_successful_lakeflow_run_without_manifest_is_failed(tmp_path: Path) -> None:
    fake_jobs = FakeJobs()
    store = VolumeStore(tmp_path)
    app = create_app(settings=settings(tmp_path), store=store, jobs=fake_jobs)
    with TestClient(app) as client:
        accepted = client.post(
            "/v1/character-jobs",
            files={"image": ("character.png", png_bytes(), "image/png")},
        ).json()
        fake_jobs.snapshot = RunSnapshot(9001, "TERMINATED", "SUCCESS", "")
        response = client.get(accepted["status_url"])
        assert response.json()["status"] == "failed"
        assert response.json()["stage"] == "result_incomplete"
        assert response.json()["error"]["code"] == "result_manifest_missing"


def test_cancelled_job_can_be_deleted_and_invalid_upload_is_rejected(
    tmp_path: Path,
) -> None:
    fake_jobs = FakeJobs()
    store = VolumeStore(tmp_path)
    app = create_app(settings=settings(tmp_path), store=store, jobs=fake_jobs)
    with TestClient(app) as client:
        invalid = client.post(
            "/v1/character-jobs",
            files={"image": ("bad.png", b"not-an-image", "image/png")},
        )
        assert invalid.status_code == 422

        accepted = client.post(
            "/v1/character-jobs",
            files={"image": ("character.png", png_bytes(), "image/png")},
        ).json()
        blocked_delete = client.delete(accepted["status_url"])
        assert blocked_delete.status_code == 409

        fake_jobs.snapshot = RunSnapshot(9001, "TERMINATED", "CANCELED", "")
        cancelled = client.get(accepted["status_url"])
        assert cancelled.json()["status"] == "cancelled"
        assert cancelled.json()["assets"] is None
        assert client.delete(accepted["status_url"]).status_code == 200


def test_uncertain_submission_recovers_with_same_idempotency_token(
    tmp_path: Path,
) -> None:
    jobs = RecoveringJobs()
    store = VolumeStore(tmp_path)
    app = create_app(settings=settings(tmp_path), store=store, jobs=jobs)
    with TestClient(app) as client:
        failed = client.post(
            "/v1/character-jobs",
            files={"image": ("character.png", png_bytes(), "image/png")},
            headers={"Idempotency-Key": "recover-me"},
        )
        assert failed.status_code == 503
        job_id = failed.json()["detail"]["job_id"]
        assert jobs.attempted_tokens == [job_id, job_id, job_id]

        jobs.available = True
        recovered = client.post(
            "/v1/character-jobs",
            files={"image": ("character.png", png_bytes(), "image/png")},
            headers={"Idempotency-Key": "recover-me"},
        )
        assert recovered.status_code == 202
        assert recovered.json()["job_id"] == job_id
        assert recovered.json()["idempotent_replay"] is True
        assert set(jobs.attempted_tokens) == {job_id}
