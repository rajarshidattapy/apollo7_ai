from __future__ import annotations

from types import SimpleNamespace

import httpx

from orpheus_video.adapters import (
    CharacterServiceClient,
    DatabricksAppAuthenticator,
)
from orpheus_video.models import CharacterBinding


def test_character_service_requires_both_authoritative_assets() -> None:
    payload = {
        "status": "completed",
        "assets": {
            "angle_grid": {
                "sha256": "a" * 64,
                "service_api_url": "/v1/character-jobs/job/assets/angle_grid",
            },
            "normalized": {
                "sha256": "b" * 64,
                "service_api_url": "/v1/character-jobs/job/assets/normalized",
            },
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/assets/angle_grid"):
            return httpx.Response(200, content=b"grid", request=request)
        return httpx.Response(200, json=payload, request=request)

    http = httpx.Client(
        base_url="https://characters.example",
        transport=httpx.MockTransport(handler),
    )
    client = CharacterServiceClient(
        "https://characters.example", client=http
    )
    binding = CharacterBinding(
        character_id="char_1", name="Rahul", character_job_id="job"
    )
    ready = client.inspect(binding)
    assert ready.ready is True
    assert ready.angle_grid_service_url
    assert ready.normalized_service_url
    assert client.fetch_asset(ready, "angle_grid") == b"grid"

    del payload["assets"]["normalized"]
    blocked = client.inspect(binding)
    assert blocked.ready is False
    assert blocked.reason_code == "character_normalized_asset_missing"


def test_app_authenticator_uses_unified_auth_bearer_token() -> None:
    class Config:
        @staticmethod
        def authenticate() -> dict[str, str]:
            return {"Authorization": "Bearer m2m-token"}

    class Workspace:
        config = Config()

    authenticator = DatabricksAppAuthenticator(
        "target-app", workspace=Workspace()
    )
    assert authenticator.headers() == {
        "Authorization": "Bearer m2m-token"
    }


def test_runtime_authenticator_exchanges_notebook_token(
    monkeypatch,
) -> None:
    class Config:
        host = "https://workspace.example"

        @staticmethod
        def authenticate() -> dict[str, str]:
            return {"Authorization": "Bearer runtime-token"}

    class Apps:
        @staticmethod
        def get(_: str):
            return SimpleNamespace(oauth2_app_client_id="target-audience")

    class Workspace:
        config = Config()
        apps = Apps()

    def exchange(url: str, *, data: dict, timeout: float):
        assert url == "https://workspace.example/oidc/v1/token"
        assert data["subject_token"] == "runtime-token"
        assert data["audience"] == "target-audience"
        request = httpx.Request("POST", url)
        return httpx.Response(
            200,
            json={"access_token": "audience-token", "expires_in": 300},
            request=request,
        )

    monkeypatch.setenv("DATABRICKS_RUNTIME_VERSION", "serverless")
    monkeypatch.setattr(httpx, "post", exchange)
    authenticator = DatabricksAppAuthenticator(
        "target-app", workspace=Workspace()
    )
    assert authenticator.headers() == {
        "Authorization": "Bearer audience-token"
    }
