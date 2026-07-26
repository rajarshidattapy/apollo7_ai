from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from fastapi.testclient import TestClient

from tribe_service.api import create_app
from tribe_service.config import Settings
from tribe_service.models import SourceInfo
from tribe_service.scoring import RawAnalysis, RawWindow


class FakeEngine:
    gpu_name = "Fake A40"

    def initialize(self) -> None:
        return None

    def analyze(
        self,
        *,
        path: Path,
        original_filename: str,
        source_sha256: str,
        source_bytes: int,
        progress: Callable[[int, int, str], None],
    ) -> RawAnalysis:
        progress(0, 1, "inferring_window_1")
        progress(1, 1, "completed_window_1")
        return RawAnalysis(
            source=SourceInfo(
                filename=original_filename,
                sha256=source_sha256,
                bytes=source_bytes,
                duration_seconds=10,
                width=1280,
                height=720,
                source_fps=24,
            ),
            windows=[
                RawWindow(
                    index=0,
                    start_seconds=0,
                    end_seconds=10,
                    timesteps=5,
                    vertex_mean=0.5,
                    vertex_std=0.1,
                    group_means={
                        "visual": 0.5,
                        "attention_control": 0.5,
                        "language_semantic": 0.4,
                        "auditory_speech": 0.3,
                        "motor_somato": 0.3,
                    },
                )
            ],
        )


def settings(tmp_path: Path) -> Settings:
    return Settings(
        api_key="test-secret",
        model_name="facebook/tribev2",
        device="cpu",
        require_cuda=False,
        data_dir=tmp_path / "data",
        cache_dir=tmp_path / "cache",
        max_video_seconds=60,
        max_upload_bytes=1024 * 1024,
        clip_seconds=10,
        fps=10,
        pass_threshold=0.58,
        calibration_path=None,
        log_level="INFO",
    )


def test_upload_requires_api_key(tmp_path: Path) -> None:
    app = create_app(settings=settings(tmp_path), engine=FakeEngine())
    with TestClient(app) as client:
        response = client.post(
            "/v1/critic/jobs",
            files={"video": ("scene.mp4", b"video", "video/mp4")},
        )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_api_key"


def test_async_upload_job_returns_generator_ready_result(tmp_path: Path) -> None:
    app = create_app(settings=settings(tmp_path), engine=FakeEngine())
    headers = {"X-API-Key": "test-secret"}
    with TestClient(app) as client:
        response = client.post(
            "/v1/critic/jobs",
            headers=headers,
            files={"video": ("scene.mp4", b"video", "video/mp4")},
            data={
                "metadata_json": (
                    '{"project_id":"project-1","scene_id":"scene-1","attempt":2}'
                )
            },
        )
        assert response.status_code == 202
        job_id = response.json()["job_id"]

        job = None
        for _ in range(100):
            poll = client.get(
                f"/v1/critic/jobs/{job_id}", headers=headers
            )
            assert poll.status_code == 200
            job = poll.json()
            if job["status"] in {"succeeded", "failed"}:
                break
            time.sleep(0.01)

        assert job is not None
        assert job["status"] == "succeeded"
        assert job["result"]["project_id"] == "project-1"
        assert job["result"]["scene_id"] == "scene-1"
        assert job["result"]["attempt"] == 2
        assert job["result"]["generator_feedback"]["decision"] == "accept"
        assert "input_path" not in job

        result = client.get(
            f"/v1/critic/jobs/{job_id}/result", headers=headers
        )
        assert result.status_code == 200
        assert 0 <= result.json()["overall_score"] <= 1
