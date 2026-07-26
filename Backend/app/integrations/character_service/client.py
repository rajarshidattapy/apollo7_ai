"""HTTP client for the Character Normalization microservice."""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import settings
from app.core.errors import AppError


class CharacterServiceClient:
    @property
    def base_url(self) -> str:
        return settings.character_service_base_url.rstrip("/")

    @property
    def token(self) -> str | None:
        return settings.character_service_token

    @property
    def timeout(self) -> float:
        return settings.character_service_timeout_seconds

    def _headers(self, *, idempotency_key: str | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def _map_error(self, response: httpx.Response) -> AppError:
        body = response.text[:2000]
        # Free Edition Apps auto-stop after ~24h and return an HTML interstitial.
        if response.status_code == 503 or "Databricks App Not Available" in body:
            return AppError(
                code="CHARACTER_APP_UNAVAILABLE",
                message=(
                    "Character App is stopped on Databricks (Free Edition auto-stops "
                    "after 24h). Open Apps → start orpheus-character-dev, wait until "
                    "Running, then retry."
                ),
                status_code=503,
                details={"upstream_status": response.status_code},
            )

        detail: Any
        try:
            detail = response.json()
        except Exception:
            detail = {"raw": body[:500]}
        return AppError(
            code="CHARACTER_SERVICE_ERROR",
            message="Character microservice request failed.",
            status_code=502 if response.status_code >= 500 else response.status_code,
            details={"upstream_status": response.status_code, "upstream": detail},
        )

    async def create_job(
        self,
        *,
        filename: str,
        content: bytes,
        content_type: str,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        files = {"image": (filename, content, content_type or "application/octet-stream")}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/v1/character-jobs",
                    headers=self._headers(idempotency_key=idempotency_key),
                    files=files,
                )
            except httpx.RequestError as exc:
                raise AppError(
                    code="CHARACTER_SERVICE_UNAVAILABLE",
                    message="Character microservice is unreachable.",
                    status_code=503,
                    details={"error": str(exc)},
                ) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        return response.json()

    async def get_job(self, job_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(
                    f"{self.base_url}/v1/character-jobs/{job_id}",
                    headers=self._headers(),
                )
            except httpx.RequestError as exc:
                raise AppError(
                    code="CHARACTER_SERVICE_UNAVAILABLE",
                    message="Character microservice is unreachable.",
                    status_code=503,
                    details={"error": str(exc)},
                ) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        return response.json()

    def _resolve_asset_url(self, job_id: str, asset_name: str, job: dict[str, Any]) -> str:
        """Prefer Databricks Files API URL; fall back to local asset route."""
        assets = job.get("assets")
        if isinstance(assets, dict):
            asset = assets.get(asset_name)
            if isinstance(asset, dict):
                files_api_url = asset.get("files_api_url")
                if isinstance(files_api_url, str) and files_api_url.strip():
                    url = files_api_url.strip()
                    if url.startswith("/"):
                        return f"{self.base_url}{url}"
                    return url
        return f"{self.base_url}/v1/character-jobs/{job_id}/assets/{asset_name}"

    async def get_asset_bytes(self, job_id: str, asset_name: str) -> tuple[bytes, str]:
        """Fetch an asset via local route or Databricks Files API."""
        job = await self.get_job(job_id)
        url = self._resolve_asset_url(job_id, asset_name, job)

        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            try:
                response = await client.get(url, headers=self._headers())
            except httpx.RequestError as exc:
                raise AppError(
                    code="CHARACTER_SERVICE_UNAVAILABLE",
                    message="Character asset download failed.",
                    status_code=503,
                    details={"error": str(exc), "url_host": urlparse(url).netloc},
                ) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        content_type = response.headers.get("content-type", "image/png")
        return response.content, content_type


character_service_client = CharacterServiceClient()
