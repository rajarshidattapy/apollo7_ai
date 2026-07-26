"""HTTP client for the Orpheus Scene / Video Generation Databricks App."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import settings
from app.core.errors import AppError


class VideoServiceClient:
    @property
    def base_url(self) -> str:
        return settings.video_service_base_url.rstrip("/")

    @property
    def token(self) -> str | None:
        return settings.video_service_token

    @property
    def timeout(self) -> float:
        return settings.video_service_timeout_seconds

    def _headers(
        self,
        *,
        idempotency_key: str | None = None,
        actor_id: str | None = None,
        if_none_match: str | None = None,
        content_type: str | None = None,
    ) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        if actor_id:
            headers["X-Orpheus-Actor-Id"] = actor_id
        if if_none_match:
            headers["If-None-Match"] = if_none_match
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def _map_error(self, response: httpx.Response) -> AppError:
        detail: Any
        try:
            detail = response.json()
        except Exception:
            detail = {"raw": response.text[:500]}
        return AppError(
            code="VIDEO_SERVICE_ERROR",
            message="Video microservice request failed.",
            status_code=502 if response.status_code >= 500 else response.status_code,
            details={"upstream_status": response.status_code, "upstream": detail},
        )

    def _unavailable(self, exc: httpx.RequestError) -> AppError:
        return AppError(
            code="VIDEO_SERVICE_UNAVAILABLE",
            message="Video microservice is unreachable.",
            status_code=503,
            details={"error": str(exc)},
        )

    async def create_job(
        self,
        body: dict[str, Any],
        *,
        idempotency_key: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/v1/video-jobs",
                    headers=self._headers(
                        idempotency_key=idempotency_key,
                        content_type="application/json",
                    ),
                    json=body,
                )
            except httpx.RequestError as exc:
                raise self._unavailable(exc) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        return response.json()

    async def get_job(
        self,
        job_id: str,
        *,
        if_none_match: str | None = None,
    ) -> tuple[int, dict[str, Any] | None, dict[str, str]]:
        """Return (status_code, json_or_none, response_headers)."""
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(
                    f"{self.base_url}/v1/video-jobs/{job_id}",
                    headers=self._headers(if_none_match=if_none_match),
                )
            except httpx.RequestError as exc:
                raise self._unavailable(exc) from exc

        headers = {
            k: v
            for k, v in response.headers.items()
            if k.lower() in {"etag", "retry-after"}
        }
        if response.status_code == 304:
            return 304, None, headers
        if response.status_code >= 400:
            raise self._map_error(response)
        return response.status_code, response.json(), headers

    async def resume(
        self, job_id: str, *, idempotency_key: str
    ) -> dict[str, Any]:
        return await self._post_empty(
            f"/v1/video-jobs/{job_id}/resume",
            idempotency_key=idempotency_key,
        )

    async def cancel(
        self, job_id: str, *, idempotency_key: str
    ) -> dict[str, Any]:
        return await self._post_empty(
            f"/v1/video-jobs/{job_id}/cancel",
            idempotency_key=idempotency_key,
        )

    async def _post_empty(
        self, path: str, *, idempotency_key: str
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    f"{self.base_url}{path}",
                    headers=self._headers(idempotency_key=idempotency_key),
                )
            except httpx.RequestError as exc:
                raise self._unavailable(exc) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        return response.json()

    async def revise_asset(
        self,
        job_id: str,
        scene_id: str,
        asset_id: str,
        *,
        instruction: str,
        expected_scene_version: int,
        expected_asset_version: int,
        idempotency_key: str,
        reference_filename: str | None = None,
        reference_content: bytes | None = None,
        reference_content_type: str | None = None,
    ) -> dict[str, Any]:
        data = {
            "instruction": instruction,
            "expected_scene_version": str(expected_scene_version),
            "expected_asset_version": str(expected_asset_version),
        }
        files = None
        if reference_content is not None:
            files = {
                "reference_image": (
                    reference_filename or "reference.png",
                    reference_content,
                    reference_content_type or "image/png",
                )
            }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/v1/video-jobs/{job_id}/scenes/"
                    f"{scene_id}/assets/{asset_id}/revisions",
                    headers=self._headers(idempotency_key=idempotency_key),
                    data=data,
                    files=files,
                )
            except httpx.RequestError as exc:
                raise self._unavailable(exc) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        return response.json()

    async def upload_audio(
        self,
        job_id: str,
        scene_id: str,
        *,
        filename: str,
        content: bytes,
        content_type: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        files = {
            "audio": (filename, content, content_type or "audio/wav"),
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/v1/video-jobs/{job_id}/scenes/{scene_id}/audio",
                    headers=self._headers(idempotency_key=idempotency_key),
                    files=files,
                )
            except httpx.RequestError as exc:
                raise self._unavailable(exc) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        return response.json()

    async def approve_scene(
        self,
        job_id: str,
        scene_id: str,
        body: dict[str, Any],
        *,
        idempotency_key: str,
        actor_id: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/v1/video-jobs/{job_id}/scenes/{scene_id}/approve",
                    headers=self._headers(
                        idempotency_key=idempotency_key,
                        actor_id=actor_id,
                        content_type="application/json",
                    ),
                    json=body,
                )
            except httpx.RequestError as exc:
                raise self._unavailable(exc) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        return response.json()

    async def retry_video(
        self,
        job_id: str,
        scene_id: str,
        body: dict[str, Any],
        *,
        idempotency_key: str,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/v1/video-jobs/{job_id}/scenes/{scene_id}/video/retry",
                    headers=self._headers(
                        idempotency_key=idempotency_key,
                        content_type="application/json",
                    ),
                    json=body,
                )
            except httpx.RequestError as exc:
                raise self._unavailable(exc) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        return response.json()

    async def get_asset_bytes(
        self,
        job_id: str,
        asset_id: str,
        *,
        version: int | None = None,
        range_header: str | None = None,
    ) -> tuple[bytes, str, int, dict[str, str]]:
        params = {"version": version} if version is not None else None
        headers = self._headers()
        if range_header:
            headers["Range"] = range_header
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            try:
                response = await client.get(
                    f"{self.base_url}/v1/video-jobs/{job_id}/assets/{asset_id}",
                    headers=headers,
                    params=params,
                )
            except httpx.RequestError as exc:
                raise self._unavailable(exc) from exc

        if response.status_code >= 400:
            raise self._map_error(response)
        content_type = response.headers.get("content-type", "application/octet-stream")
        passthrough = {
            k: v
            for k, v in response.headers.items()
            if k.lower()
            in {
                "content-range",
                "accept-ranges",
                "etag",
                "cache-control",
                "content-disposition",
            }
        }
        return response.content, content_type, response.status_code, passthrough


video_service_client = VideoServiceClient()
