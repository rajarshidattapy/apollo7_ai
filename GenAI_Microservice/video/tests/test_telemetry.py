from __future__ import annotations

from types import SimpleNamespace

from orpheus_video.models import (
    CreateVideoJobRequest,
    JobState,
    JobStatus,
    utc_now_iso,
)
from orpheus_video.telemetry import DatabricksSqlStateObserver


def state() -> JobState:
    now = utc_now_iso()
    request = CreateVideoJobRequest.model_validate(
        {
            "project": {
                "project_id": "project",
                "title": "Test",
                "fps": 24,
                "total_duration_seconds": 4,
                "total_frames": 96,
                "character_prompts": [],
                "screenplay": {
                    "version": 1,
                    "title": "Test",
                    "scenes": [
                        {
                            "title": "Scene",
                            "dialogue": [],
                            "narration": [],
                        }
                    ],
                },
                "scene_prompts": [
                    {
                        "scene_id": "scene_1",
                        "sequence_number": 1,
                        "title": "Scene",
                        "duration_seconds": 4,
                        "start_seconds": 0,
                        "end_seconds": 4,
                        "start_frame": 0,
                        "end_frame": 96,
                        "location": "Room",
                        "characters_present": [],
                        "video_prompt": "A room.",
                        "camera_angles": [],
                        "start_frame_description": "Room.",
                    }
                ],
            },
            "character_bindings": [],
            "output": {"aspect_ratio": "16:9", "resolution": "1080p"},
        }
    )
    return JobState(
        job_id="00000000-0000-4000-8000-000000000001",
        project_id="project",
        project_revision=1,
        source_hash="a" * 64,
        status=JobStatus.ACCEPTED,
        stage="accepted",
        state_version=1,
        created_at=now,
        updated_at=now,
        source=request,
        output=request.output,
        prompt_version="test",
        model_versions={},
        character_bindings=[],
        character_dependencies=[],
    )


def test_sql_observer_retries_delta_concurrency(monkeypatch) -> None:
    calls = 0

    class Statements:
        def execute_statement(self, **_):
            nonlocal calls
            calls += 1
            if calls < 3:
                error = "[DELTA_CONCURRENT_APPEND] conflict"
                return SimpleNamespace(
                    status=SimpleNamespace(state="FAILED", error=error)
                )
            return SimpleNamespace(
                status=SimpleNamespace(state="SUCCEEDED", error=None)
            )

    workspace = SimpleNamespace(statement_execution=Statements())
    monkeypatch.setattr("orpheus_video.telemetry.time.sleep", lambda _: None)
    observer = DatabricksSqlStateObserver(
        warehouse_id="warehouse",
        jobs_table="catalog.schema.video_jobs",
        workspace=workspace,
    )
    observer.persist(state())
    assert calls == 3
