from __future__ import annotations

import base64
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.config import Settings, settings


class GeneratedImage(BaseModel):
    content: bytes = Field(repr=False)
    mime_type: str = "image/png"
    model: str
    request_id: str | None = None
    revised_prompt: str | None = None
    usage: dict[str, Any] = Field(default_factory=dict)


class CharacterJob(BaseModel):
    job_id: str
    status: str
    stage: str | None = None
    assets: dict[str, Any] = Field(default_factory=dict)
    missing_angles: list[str] = Field(default_factory=list)
    costs: dict[str, Any] = Field(default_factory=dict)
    error: dict[str, Any] | None = None


class CinematicAssetServiceClient:
    def __init__(
        self,
        runtime: Settings = settings,
        *,
        media_transport: httpx.AsyncBaseTransport | None = None,
        character_transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.settings = runtime
        self.media_transport = media_transport
        self.character_transport = character_transport

    def _media_headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "X-Orpheus-Worker-Token": (
                self.settings.cinematic_worker_proxy_token or ""
            ),
        }
        if self.settings.media_service_token:
            headers["Authorization"] = f"Bearer {self.settings.media_service_token}"
        return headers

    def _character_headers(
        self,
        *,
        idempotency_key: str | None = None,
    ) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.settings.character_service_token:
            headers["Authorization"] = f"Bearer {self.settings.character_service_token}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    async def generate_image(
        self,
        *,
        prompt: str,
        references: list[tuple[bytes, str]] | None = None,
    ) -> GeneratedImage:
        if self.settings.cinematic_media_mode == "openai":
            return await self._generate_openai_image(
                prompt=prompt,
                references=references,
            )
        files = [
            (
                "reference",
                (f"reference-{index}.png", content, mime_type),
            )
            for index, (content, mime_type) in enumerate(references or [], start=1)
        ]
        async with httpx.AsyncClient(
            base_url=self.settings.media_service_base_url,
            timeout=self.settings.media_job_timeout_seconds,
            transport=self.media_transport,
        ) as client:
            response = await client.post(
                "/api/internal/providers/openai/image",
                data={"prompt": prompt},
                files=files,
                headers=self._media_headers(),
            )
            response.raise_for_status()
            payload = response.json()
        encoded = payload.get("b64_json")
        if not isinstance(encoded, str) or not encoded:
            raise ValueError("Image provider returned no image data.")
        try:
            content = base64.b64decode(encoded, validate=True)
        except ValueError as error:
            raise ValueError("Image provider returned invalid base64 data.") from error
        if not content:
            raise ValueError("Image provider returned an empty image.")
        return GeneratedImage(
            content=content,
            model=str(payload.get("model") or "unknown"),
            request_id=payload.get("request_id"),
            revised_prompt=payload.get("revised_prompt"),
            usage=payload.get("usage") or {},
        )

    async def _generate_openai_image(
        self,
        *,
        prompt: str,
        references: list[tuple[bytes, str]] | None,
    ) -> GeneratedImage:
        api_key = (self.settings.openai_api_key or "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is required for image generation.")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        }
        source_images = list(references or [])
        async with httpx.AsyncClient(
            base_url=self.settings.openai_api_base_url,
            timeout=self.settings.media_job_timeout_seconds,
            transport=self.media_transport,
        ) as client:
            if source_images:
                files = [
                    (
                        "image[]",
                        (f"reference-{index}.png", content, mime_type),
                    )
                    for index, (content, mime_type) in enumerate(
                        source_images,
                        start=1,
                    )
                ]
                response = await client.post(
                    "/images/edits",
                    data={
                        "model": self.settings.openai_image_model,
                        "prompt": prompt,
                        "size": "1536x1024",
                        "quality": "high",
                        "output_format": "png",
                    },
                    files=files,
                    headers=headers,
                )
            else:
                response = await client.post(
                    "/images/generations",
                    json={
                        "model": self.settings.openai_image_model,
                        "prompt": prompt,
                        "size": "1536x1024",
                        "quality": "high",
                        "output_format": "png",
                    },
                    headers=headers,
                )
            response.raise_for_status()
            payload = response.json()
        data = payload.get("data") or []
        encoded = data[0].get("b64_json") if data else None
        if not isinstance(encoded, str) or not encoded:
            raise ValueError("OpenAI returned no image data.")
        try:
            content = base64.b64decode(encoded, validate=True)
        except ValueError as error:
            raise ValueError("OpenAI returned invalid base64 image data.") from error
        return GeneratedImage(
            content=content,
            model=self.settings.openai_image_model,
            request_id=response.headers.get("x-request-id"),
            revised_prompt=(data[0].get("revised_prompt") if data else None),
            usage=payload.get("usage") or {},
        )

    async def create_character_job(
        self,
        *,
        image: bytes,
        mime_type: str,
        idempotency_key: str,
    ) -> CharacterJob:
        async with httpx.AsyncClient(
            base_url=self.settings.character_service_base_url,
            timeout=120,
            transport=self.character_transport,
        ) as client:
            response = await client.post(
                "/v1/character-jobs",
                files={"image": ("identity.png", image, mime_type)},
                headers=self._character_headers(idempotency_key=idempotency_key),
            )
            response.raise_for_status()
            payload = response.json()
        return CharacterJob(
            job_id=str(payload["job_id"]),
            status=str(payload.get("status") or "queued"),
            stage="submitted",
        )

    async def character_status(self, job_id: str) -> CharacterJob:
        async with httpx.AsyncClient(
            base_url=self.settings.character_service_base_url,
            timeout=60,
            transport=self.character_transport,
        ) as client:
            response = await client.get(
                f"/v1/character-jobs/{job_id}",
                headers=self._character_headers(),
            )
            response.raise_for_status()
            payload = response.json()
        return CharacterJob(
            job_id=job_id,
            status=str(payload.get("status") or "unknown"),
            stage=payload.get("stage"),
            assets=payload.get("assets") or {},
            missing_angles=payload.get("missing_angles") or [],
            costs=payload.get("costs") or {},
            error=payload.get("error"),
        )

    async def character_asset(
        self,
        *,
        job_id: str,
        asset_name: str,
    ) -> tuple[bytes, str]:
        if asset_name not in {"source", "normalized", "angle_grid"}:
            raise ValueError("Unsupported character asset.")
        async with httpx.AsyncClient(
            base_url=self.settings.character_service_base_url,
            timeout=120,
            transport=self.character_transport,
        ) as client:
            response = await client.get(
                f"/v1/character-jobs/{job_id}/assets/{asset_name}",
                headers=self._character_headers(),
            )
            response.raise_for_status()
            return (
                response.content,
                response.headers.get("content-type", "image/png"),
            )


cinematic_asset_service_client = CinematicAssetServiceClient()
