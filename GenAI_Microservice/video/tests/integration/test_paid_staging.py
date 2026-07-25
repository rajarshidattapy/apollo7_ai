from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from pathlib import Path

import httpx
import pytest

pytestmark = pytest.mark.integration


def require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        pytest.skip(f"{name} is required")
    return value


def test_paid_staging_generates_reviewable_anchors_and_optional_scene() -> None:
    if os.getenv("RUN_VIDEO_INTEGRATION") != "1":
        pytest.skip("Set RUN_VIDEO_INTEGRATION=1 to spend provider credit")
    app_url = require("VIDEO_APP_URL").rstrip("/")
    token = require("DATABRICKS_TOKEN")
    request_path = Path(require("VIDEO_INTEGRATION_REQUEST"))
    body = json.loads(request_path.read_text(encoding="utf-8"))
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": f"paid-video-smoke-{uuid.uuid4()}",
    }
    unauthenticated = httpx.get(
        f"{app_url}/health", follow_redirects=False, timeout=30.0
    )
    assert unauthenticated.status_code in {302, 401, 403}
    with httpx.Client(base_url=app_url, timeout=120.0) as client:
        created = client.post("/v1/video-jobs", headers=headers, json=body)
        created.raise_for_status()
        job_id = created.json()["job_id"]
        deadline = time.monotonic() + 7200
        state = {}
        while time.monotonic() < deadline:
            response = client.get(
                f"/v1/video-jobs/{job_id}",
                headers={"Authorization": f"Bearer {token}"},
            )
            response.raise_for_status()
            state = response.json()
            if state["status"] in {
                "awaiting_scene_approval",
                "failed",
                "cancelled",
            }:
                break
            time.sleep(float(response.headers.get("Retry-After", "5")))
        assert state["status"] == "awaiting_scene_approval", state.get("error")
        assert len(state["scenes"]) == 5
        assert len(state["assets"]) >= 12
        for asset in state["assets"].values():
            if asset["kind"] not in {"start_frame", "end_frame"}:
                continue
            version = next(
                item
                for item in asset["versions"]
                if item["version"] == asset["current_version"]
            )
            downloaded = client.get(
                version["content_url"],
                headers={"Authorization": f"Bearer {token}"},
            )
            downloaded.raise_for_status()
            assert hashlib.sha256(downloaded.content).hexdigest() == (
                version["sha256"]
            )

        if os.getenv("VIDEO_INTEGRATION_APPROVE_FIRST_SCENE") != "1":
            return
        scene = state["scenes"][0]
        approval_assets = []
        for asset_id in scene["asset_ids"]:
            asset = state["assets"][asset_id]
            version = next(
                item
                for item in asset["versions"]
                if item["version"] == asset["current_version"]
            )
            approval_assets.append(
                {
                    "asset_id": asset_id,
                    "version": version["version"],
                    "sha256": version["sha256"],
                }
            )
        approved = client.post(
            f"/v1/video-jobs/{job_id}/scenes/{scene['scene_id']}/approve",
            headers={
                "Authorization": f"Bearer {token}",
                "Idempotency-Key": f"approve-{uuid.uuid4()}",
                "X-Orpheus-Actor-Id": "paid-staging-smoke",
            },
            json={
                "scene_version": scene["scene_version"],
                "assets": approval_assets,
                "audio_version": None,
            },
        )
        approved.raise_for_status()
