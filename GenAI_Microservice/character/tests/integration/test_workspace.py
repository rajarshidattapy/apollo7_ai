from __future__ import annotations

import hashlib
import os
import time
import uuid
from pathlib import Path

import httpx
import pytest

pytestmark = pytest.mark.integration


def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        pytest.skip(f"{name} is required for the workspace integration test")
    return value


@pytest.mark.skipif(
    os.getenv("RUN_DATABRICKS_INTEGRATION") != "1",
    reason="set RUN_DATABRICKS_INTEGRATION=1 to spend credit in a deployed workspace",
)
def test_workspace_generation_assets_delta_and_authorization() -> None:
    app_url = required("CHARACTER_APP_URL").rstrip("/")
    workspace_url = required("DATABRICKS_HOST").rstrip("/")
    token = required("DATABRICKS_TOKEN")
    warehouse_id = required("DATABRICKS_WAREHOUSE_ID")
    events_table = required("CHARACTER_EVENTS_TABLE")
    fixture = Path(required("CHARACTER_INTEGRATION_IMAGE"))
    assert fixture.is_file()

    with httpx.Client(timeout=60.0, follow_redirects=False) as anonymous:
        assert anonymous.get(f"{app_url}/health").status_code in {302, 401, 403}

    headers = {"Authorization": f"Bearer {token}"}
    with httpx.Client(headers=headers, timeout=180.0) as client:
        with fixture.open("rb") as image:
            created = client.post(
                f"{app_url}/v1/character-jobs",
                headers={"Idempotency-Key": f"integration-{uuid.uuid4()}"},
                files={"image": (fixture.name, image, "application/octet-stream")},
            )
        assert created.status_code == 202, created.text
        accepted = created.json()

        deadline = time.monotonic() + 35 * 60
        while True:
            response = client.get(f"{app_url}{accepted['status_url']}")
            assert response.status_code == 200, response.text
            result = response.json()
            if result["status"] in {
                "completed",
                "completed_with_warnings",
                "failed",
                "cancelled",
            }:
                break
            assert time.monotonic() < deadline, result
            time.sleep(10)

        assert result["status"] in {"completed", "completed_with_warnings"}, result
        assert set(result["assets"]) == {"source", "normalized", "angle_grid"}
        for asset in result["assets"].values():
            downloaded = client.get(asset["files_api_url"])
            assert downloaded.status_code == 200, downloaded.text
            assert len(downloaded.content) == asset["bytes"]
            assert hashlib.sha256(downloaded.content).hexdigest() == asset["sha256"]

        unauthenticated_asset = httpx.get(
            result["assets"]["angle_grid"]["files_api_url"],
            timeout=30.0,
            follow_redirects=False,
        )
        assert unauthenticated_asset.status_code in {302, 401, 403}

        statement = client.post(
            f"{workspace_url}/api/2.0/sql/statements",
            json={
                "warehouse_id": warehouse_id,
                "statement": (
                    f"SELECT COUNT(*) AS event_count FROM {events_table} "
                    f"WHERE job_id = '{accepted['job_id']}'"
                ),
                "wait_timeout": "30s",
                "on_wait_timeout": "CONTINUE",
            },
        )
        assert statement.status_code == 200, statement.text
        statement_result = statement.json()
        statement_id = statement_result["statement_id"]
        while statement_result["status"]["state"] in {"PENDING", "RUNNING"}:
            time.sleep(2)
            statement_result = client.get(
                f"{workspace_url}/api/2.0/sql/statements/{statement_id}"
            ).json()
        assert statement_result["status"]["state"] == "SUCCEEDED", statement_result
        event_count = int(statement_result["result"]["data_array"][0][0])
        assert event_count >= 9
