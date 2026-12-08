from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

import httpx

from .models import CharacterBinding, CharacterDependency


class DatabricksAppAuthenticator:
    """Authenticate App M2M directly and exchange Lakeflow runtime tokens."""

    def __init__(self, app_name: str, workspace: Any | None = None):
        if workspace is None:
            from databricks.sdk import WorkspaceClient

            workspace = WorkspaceClient()
        self.app_name = app_name
        self.workspace = workspace
        self._headers: dict[str, str] | None = None
        self._expires_at = 0.0
        self._lock = threading.Lock()

    def headers(self) -> dict[str, str]:
        authorization = self.workspace.config.authenticate().get(
            "Authorization", ""
        )
        if not authorization.startswith("Bearer "):
            raise RuntimeError("Workspace bearer token is unavailable")
        if not (
            os.getenv("DATABRICKS_RUNTIME_VERSION")
            or os.getenv("DB_IS_DRIVER")
        ):
            return {"Authorization": authorization}
        with self._lock:
            if (
                self._headers is not None
                and time.monotonic() < self._expires_at - 60
            ):
                return dict(self._headers)
            app = self.workspace.apps.get(self.app_name)
            audience = getattr(app, "oauth2_app_client_id", None)
            if not audience:
                raise RuntimeError("Target App OAuth audience is unavailable")
            response = httpx.post(
                f"{self.workspace.config.host.rstrip('/')}/oidc/v1/token",
                data={
                    "grant_type": (
                        "urn:ietf:params:oauth:grant-type:token-exchange"
                    ),
                    "subject_token": authorization.removeprefix(
                        "Bearer "
                    ).strip(),
                    "subject_token_type": (
                        "urn:databricks:params:oauth:token-type:"
                        "personal-access-token"
                    ),
                    "requested_token_type": (
                        "urn:ietf:params:oauth:token-type:access_token"
                    ),
                    "scope": "all-apis",
                    "audience": audience,
                },
                timeout=30.0,
            )
            response.raise_for_status()
            token_payload = response.json()
            access_token = token_payload.get("access_token")
            if not access_token:
                raise RuntimeError(
                    "App token exchange returned no access token"
                )
            self._headers = {
                "Authorization": f"Bearer {access_token}"
            }
            self._expires_at = time.monotonic() + float(
                token_payload.get("expires_in") or 300
            )
            return dict(self._headers)


class CharacterServiceClient:
    """HTTP adapter for the separately-owned character microservice."""

    def __init__(
        self,
        base_url: str,
        *,
        token: str = "",
        authenticator: DatabricksAppAuthenticator | None = None,
        timeout_seconds: float = 30.0,
        client: httpx.Client | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.authenticator = authenticator
        self.timeout = timeout_seconds
        self.client = client

    def _headers(self) -> dict[str, str]:
        if self.authenticator is not None:
            return self.authenticator.headers()
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def inspect(self, binding: CharacterBinding) -> CharacterDependency:
        if not self.base_url:
            return CharacterDependency(
                **binding.model_dump(),
                status="unavailable",
                reason_code="character_service_not_configured",
            )
        try:
            if self.client is not None:
                response = self.client.get(
                    f"/v1/character-jobs/{binding.character_job_id}",
                    headers=self._headers(),
                )
            else:
                response = httpx.get(
                    f"{self.base_url}/v1/character-jobs/"
                    f"{binding.character_job_id}",
                    headers=self._headers(),
                    timeout=self.timeout,
                    follow_redirects=False,
                )
        except httpx.HTTPError:
            return CharacterDependency(
                **binding.model_dump(),
                status="unavailable",
                reason_code="character_status_unavailable",
            )
        if response.status_code == 404:
            return CharacterDependency(
                **binding.model_dump(),
                status="missing",
                reason_code="character_job_not_found",
            )
        if response.status_code >= 300:
            return CharacterDependency(
                **binding.model_dump(),
                status="unavailable",
                reason_code="character_status_unavailable",
            )
        try:
            payload = response.json()
        except json.JSONDecodeError:
            payload = {}
        status = str(payload.get("status") or "unknown")
        assets = payload.get("assets") or {}
        grid = assets.get("angle_grid") or {}
        normalized = assets.get("normalized") or {}
        grid_service_url = grid.get("service_api_url")
        normalized_service_url = normalized.get("service_api_url")
        ready = (
            status in {"completed", "completed_with_warnings"}
            and bool(grid.get("sha256"))
            and bool(grid_service_url or grid.get("files_api_url"))
            and bool(normalized.get("sha256"))
            and bool(
                normalized_service_url or normalized.get("files_api_url")
            )
        )
        reason = None
        if not ready:
            if status in {"failed", "cancelled", "deleted"}:
                reason = "character_job_terminal_without_asset"
            elif status in {"completed", "completed_with_warnings"}:
                reason = (
                    "character_angle_grid_missing"
                    if not (
                        grid.get("sha256")
                        and (grid_service_url or grid.get("files_api_url"))
                    )
                    else "character_normalized_asset_missing"
                )
            else:
                reason = "character_job_not_ready"
        return CharacterDependency(
            **binding.model_dump(),
            status=status,
            ready=ready,
            reason_code=reason,
            angle_grid_sha256=grid.get("sha256"),
            angle_grid_url=grid.get("files_api_url"),
            angle_grid_service_url=grid_service_url,
            normalized_sha256=normalized.get("sha256"),
            normalized_url=normalized.get("files_api_url"),
            normalized_service_url=normalized_service_url,
        )

    def fetch_asset(self, dependency: CharacterDependency, kind: str) -> bytes:
        url = (
            dependency.angle_grid_service_url
            or dependency.angle_grid_url
            if kind == "angle_grid"
            else dependency.normalized_service_url or dependency.normalized_url
        )
        if not url:
            raise RuntimeError(f"Character asset {kind} is unavailable")
        if self.client is not None:
            response = self.client.get(url, headers=self._headers())
        else:
            if url.startswith("/"):
                url = f"{self.base_url}{url}"
            response = httpx.get(
                url,
                headers=self._headers(),
                timeout=60.0,
                follow_redirects=False,
            )
        response.raise_for_status()
        return response.content


class StaticCharacterGateway:
    """Local/test adapter with explicitly supplied character snapshots."""

    def __init__(
        self,
        dependencies: dict[str, CharacterDependency] | None = None,
        assets: dict[tuple[str, str], bytes] | None = None,
    ):
        self.dependencies = dependencies or {}
        self.assets = assets or {}

    def inspect(self, binding: CharacterBinding) -> CharacterDependency:
        return self.dependencies.get(
            binding.character_job_id,
            CharacterDependency(
                **binding.model_dump(),
                status="completed",
                ready=True,
                angle_grid_sha256="0" * 64,
                angle_grid_url=(
                    f"/v1/character-jobs/{binding.character_job_id}/assets/angle_grid"
                ),
                normalized_sha256="1" * 64,
                normalized_url=(
                    f"/v1/character-jobs/{binding.character_job_id}/assets/normalized"
                ),
            ),
        )

    def fetch_asset(self, dependency: CharacterDependency, kind: str) -> bytes:
        return self.assets[(dependency.character_job_id, kind)]
