from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from pydantic import BaseModel, Field

from app.config import Settings, settings


class AudioRender(BaseModel):
    job_id: str
    duration_seconds: float
    audio_url: str
    captions_url: str | None = None
    data_url: str | None = None
    has_music: bool = False
    voices: dict[str, str] = Field(default_factory=dict)
    captions: list[dict[str, Any]] = Field(default_factory=list)
    cue_sheet: list[dict[str, Any]] = Field(default_factory=list)
    content: bytes | None = Field(default=None, repr=False)
    mime_type: str = "audio/wav"


class CinematicAudioServiceClient:
    def __init__(
        self,
        runtime: Settings = settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.settings = runtime
        self.transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self.settings.audio_service_token:
            headers["Authorization"] = f"Bearer {self.settings.audio_service_token}"
        return headers

    async def render(
        self,
        *,
        script: str,
        music: bool = True,
    ) -> AudioRender:
        if self.settings.cinematic_media_mode == "openai":
            return await self._render_openai(script=script)
        async with httpx.AsyncClient(
            base_url=self.settings.audio_service_base_url,
            timeout=self.settings.media_job_timeout_seconds,
            transport=self.transport,
        ) as client:
            response = await client.post(
                "/api/audio/render",
                json={"script": script, "music": music},
                headers=self._headers(),
            )
            response.raise_for_status()
            payload = response.json()
        audio_url = self._safe_asset_path(payload.get("audio_url"))
        job_id = str(payload.get("job") or payload.get("job_id") or "")
        if not job_id:
            raise ValueError("Audio service returned no job ID.")
        return AudioRender(
            job_id=job_id,
            duration_seconds=float(
                payload.get("duration_seconds") or payload.get("duration") or 0
            ),
            audio_url=audio_url,
            captions_url=self._optional_asset_path(payload.get("srt_url")),
            data_url=self._optional_asset_path(payload.get("data_url")),
            has_music=bool(payload.get("has_music")),
            voices=payload.get("voices") or {},
            captions=payload.get("captions") or [],
            cue_sheet=payload.get("cue_sheet") or [],
        )

    async def _render_openai(self, *, script: str) -> AudioRender:
        api_key = (self.settings.openai_api_key or "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is required for speech generation.")
        async with httpx.AsyncClient(
            base_url=self.settings.openai_api_base_url,
            timeout=self.settings.media_job_timeout_seconds,
            transport=self.transport,
        ) as client:
            response = await client.post(
                "/audio/speech",
                json={
                    "model": self.settings.openai_tts_model,
                    "voice": self.settings.openai_tts_voice,
                    "input": script,
                    "response_format": "wav",
                },
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Accept": "audio/wav",
                },
            )
            response.raise_for_status()
        content = response.content
        if not content:
            raise ValueError("OpenAI returned empty speech audio.")
        return AudioRender(
            job_id=response.headers.get("x-request-id") or str(uuid4()),
            duration_seconds=0,
            audio_url="openai://speech",
            has_music=False,
            voices={"Narrator": self.settings.openai_tts_voice},
            content=content,
            mime_type=response.headers.get("content-type", "audio/wav"),
        )

    async def asset(self, path: str) -> tuple[bytes, str]:
        safe_path = self._safe_asset_path(path)
        async with httpx.AsyncClient(
            base_url=self.settings.audio_service_base_url,
            timeout=120,
            transport=self.transport,
        ) as client:
            response = await client.get(
                safe_path,
                headers=self._headers(),
            )
            response.raise_for_status()
            return (
                response.content,
                response.headers.get(
                    "content-type",
                    "application/octet-stream",
                ),
            )

    @classmethod
    def _optional_asset_path(cls, value: Any) -> str | None:
        return cls._safe_asset_path(value) if value else None

    @staticmethod
    def _safe_asset_path(value: Any) -> str:
        if not isinstance(value, str):
            raise TypeError("Audio service returned an invalid asset path.")
        parsed = urlsplit(value)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith("/out/"):
            raise ValueError("Audio service asset path is outside /out.")
        if ".." in parsed.path.split("/"):
            raise ValueError("Audio service asset path contains traversal.")
        return parsed.path


cinematic_audio_service_client = CinematicAudioServiceClient()
