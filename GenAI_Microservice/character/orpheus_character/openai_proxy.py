from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ProxyRequestError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        body: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.body = body or {}


@dataclass(frozen=True)
class ProxyImage:
    b64_json: str


@dataclass(frozen=True)
class ProxyResponse:
    data: list[ProxyImage]
    usage: dict[str, Any] | None
    _request_id: str | None = None


class DatabricksAppImageProxy:
    """OpenAI-compatible image edit client routed through a private Databricks App."""

    def __init__(
        self,
        *,
        proxy_url: str,
        proxy_token: str,
        proxy_app_name: str = "",
        workspace_client: Any | None = None,
    ):
        if not proxy_url.startswith("https://"):
            raise ValueError("OpenAI proxy URL must use HTTPS")
        proxy_token = proxy_token.strip()
        if not proxy_token:
            raise ValueError("OpenAI proxy token is empty")
        if workspace_client is None:
            from databricks.sdk import WorkspaceClient

            workspace_client = WorkspaceClient()
        self.proxy_url = proxy_url.rstrip("/")
        self.proxy_token = proxy_token
        self.proxy_app_name = proxy_app_name.strip()
        self.workspace = workspace_client
        self._audience_headers: dict[str, str] | None = None
        self.images = self

    async def _authorization_headers(self) -> dict[str, str]:
        if not self.proxy_app_name:
            return dict(self.workspace.config.authenticate())
        if self._audience_headers is not None:
            return dict(self._audience_headers)

        import httpx

        app = await asyncio.to_thread(
            self.workspace.apps.get,
            self.proxy_app_name,
        )
        audience = getattr(app, "oauth2_app_client_id", None)
        if not audience:
            raise ProxyRequestError(
                "Databricks App OAuth client ID is unavailable",
                status_code=502,
                code="proxy_oauth_audience_missing",
            )
        authorization = self.workspace.config.authenticate().get(
            "Authorization",
            "",
        )
        if not authorization.startswith("Bearer "):
            raise ProxyRequestError(
                "Lakeflow notebook authentication is unavailable",
                status_code=502,
                code="proxy_subject_token_missing",
            )
        subject_token = authorization.removeprefix("Bearer ").strip()
        token_url = f"{self.workspace.config.host.rstrip('/')}/oidc/v1/token"
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                token_url,
                data={
                    "grant_type": (
                        "urn:ietf:params:oauth:grant-type:token-exchange"
                    ),
                    "subject_token": subject_token,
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
            )
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        access_token = (
            payload.get("access_token") if isinstance(payload, dict) else None
        )
        if response.status_code >= 300 or not access_token:
            raise ProxyRequestError(
                "Databricks App audience token exchange failed",
                status_code=response.status_code,
                code="proxy_token_exchange_failed",
            )
        self._audience_headers = {
            "Authorization": f"Bearer {access_token}",
        }
        return dict(self._audience_headers)

    async def edit(
        self,
        *,
        model: str,
        image: list[Any],
        prompt: str,
        size: str,
        quality: str,
        background: str,
        output_format: str,
    ) -> ProxyResponse:
        import httpx

        files = []
        for index, handle in enumerate(image):
            name = Path(getattr(handle, "name", f"reference-{index}.png")).name
            files.append(("image", (name, handle.read(), "image/png")))
        headers = await self._authorization_headers()
        headers["X-Orpheus-Worker-Token"] = self.proxy_token
        async with httpx.AsyncClient(timeout=210.0, follow_redirects=False) as client:
            response = await client.post(
                f"{self.proxy_url}/api/internal/openai-images/edit",
                headers=headers,
                data={
                    "model": model,
                    "prompt": prompt,
                    "size": size,
                    "quality": quality,
                    "background": background,
                    "output_format": output_format,
                },
                files=files,
            )
        payload: dict[str, Any]
        try:
            decoded = response.json()
            payload = decoded if isinstance(decoded, dict) else {}
        except ValueError:
            payload = {}
        if response.status_code >= 300:
            detail = payload.get("detail")
            detail = detail if isinstance(detail, dict) else payload
            raise ProxyRequestError(
                str(detail.get("message") or "OpenAI proxy request failed"),
                status_code=int(
                    detail.get("status_code") or response.status_code
                ),
                code=detail.get("code"),
                body=detail,
            )
        data = payload.get("data")
        if not isinstance(data, list) or not data or not data[0].get("b64_json"):
            raise ProxyRequestError(
                "OpenAI proxy returned no image data",
                status_code=502,
                code="proxy_response_invalid",
            )
        return ProxyResponse(
            data=[ProxyImage(str(item["b64_json"])) for item in data],
            usage=payload.get("usage"),
            _request_id=payload.get("request_id"),
        )
