import os
import shutil
import subprocess
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app

pytestmark = pytest.mark.integration


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_INTEGRATION") != "1",
    reason="Set RUN_DATABASE_INTEGRATION=1 with a migrated test PostgreSQL database.",
)
def test_story_to_downloadable_cinematic_master(tmp_path) -> None:
    owner_id = str(uuid4())
    headers = {"X-User-Id": owner_id}
    story = (
        "At dawn, a signal keeper discovers the final beacon is failing. "
        "She crosses the abandoned station with its worn ignition key while "
        "a storm closes over the valley. At the tower she must choose between "
        "escaping safely and relighting the beacon for strangers. She turns "
        "the key, the light returns, and the storm reveals a path home."
    )

    with TestClient(app) as client:
        response = client.post(
            "/v1/cinematic/projects",
            headers=headers,
            json={
                "title": "The Last Signal",
                "story": story,
                "genre": "grounded science-fiction drama",
                "tone": ["tense", "hopeful"],
                "target_duration_seconds": 30,
            },
        )
        assert response.status_code == 201, response.text
        project = response.json()
        project_id = project["id"]
        assert project["stage"] == "brief_review"

        expected_stages = {
            "brief": "script_review",
            "script": "world_review",
            "world": "voice_review",
            "voice": "storyboard_review",
            "storyboard": "final_cut_review",
        }
        for gate, expected_stage in expected_stages.items():
            response = client.post(
                f"/v1/cinematic/projects/{project_id}/gates/{gate}",
                headers=headers,
                json={"decision": "approved"},
            )
            assert response.status_code == 200, response.text
            project = response.json()["project"]
            assert project["stage"] == expected_stage

        assert len(project["tasks"]) == 11
        assert all(task["status"] == "completed" for task in project["tasks"])
        kinds = {artifact["kind"] for artifact in project["artifacts"]}
        assert {
            "creative_brief",
            "script",
            "character",
            "location",
            "prop",
            "visual_bible",
            "voice",
            "shot",
            "storyboard",
            "preview_clip",
            "final_clip",
            "edit_timeline",
            "delivery",
        }.issubset(kinds)

        response = client.get("/v1/cinematic/providers", headers=headers)
        assert response.status_code == 200, response.text
        providers = {item["provider_id"]: item for item in response.json()}
        assert providers["local_simulator"]["configured"] is True
        assert providers["veo_3_1"]["configured"] is False

        response = client.get(
            f"/v1/cinematic/projects/{project_id}/provider-package",
            headers=headers,
        )
        assert response.status_code == 200, response.text
        provider_package = response.json()
        assert provider_package["ready"] is False
        assert provider_package["generation_duration_seconds"] == 30
        assert provider_package["target_duration_seconds"] == 30
        assert provider_package["blockers"]

        response = client.get(
            f"/v1/cinematic/projects/{project_id}/master",
            headers=headers,
        )
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("video/mp4")
        master = tmp_path / "master.mp4"
        master.write_bytes(response.content)
        assert master.stat().st_size > 10_000

        ffprobe = shutil.which("ffprobe")
        assert ffprobe, "ffprobe is required for the media integration assertion"
        probe = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "stream=codec_name,width,height,r_frame_rate",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1",
                master.as_posix(),
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        assert "codec_name=h264" in probe
        assert "codec_name=aac" in probe
        assert "width=1920" in probe
        assert "height=1080" in probe
        assert "r_frame_rate=24/1" in probe
        assert "duration=30." in probe

        response = client.post(
            f"/v1/cinematic/projects/{project_id}/gates/final_cut",
            headers=headers,
            json={"decision": "approved"},
        )
        assert response.status_code == 200, response.text
        completed = response.json()["project"]
        assert completed["stage"] == "completed"
        assert completed["status"] == "COMPLETED"
        assert completed["pending_gate"] is None
        assert completed["progress"] == 1.0
