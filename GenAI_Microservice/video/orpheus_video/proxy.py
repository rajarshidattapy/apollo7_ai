from __future__ import annotations

import base64
import json
from typing import Any

import httpx

from .adapters import DatabricksAppAuthenticator
from .ports import GeneratedImage, GeneratedVideo, StructuredResult


class ProviderProxyError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_proxy_error",
        status_code: int = 500,
        retryable: bool = False,
    ):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
        self.retryable = retryable


class DatabricksProviderProxy:
    """Worker-side client for the private provider endpoints in the Video App."""

    def __init__(
        self,
        *,
        proxy_url: str,
        app_name: str,
        worker_token: str,
        video_model: str = "sora-2-pro",
        authenticator: DatabricksAppAuthenticator | None = None,
    ):
        if not proxy_url.startswith("https://"):
            raise ValueError("Provider proxy URL must use HTTPS")
        if not worker_token.strip():
            raise ValueError("Worker proxy token is required")
        self.proxy_url = proxy_url.rstrip("/")
        self.worker_token = worker_token.strip()
        self.authenticator = authenticator or DatabricksAppAuthenticator(app_name)
        self.model = video_model
        self.image_model = "gpt-image-2"
        self.planner_model = "gpt-5.6"

    def _headers(self) -> dict[str, str]:
        headers = self.authenticator.headers()
        headers["X-Orpheus-Worker-Token"] = self.worker_token
        return headers

    @staticmethod
    def _decode(response: httpx.Response) -> dict[str, Any]:
        try:
            payload = response.json()
        except json.JSONDecodeError:
            payload = {}
        if response.status_code >= 300:
            detail = payload.get("error") or payload.get("detail") or payload
            message = (
                detail.get("message")
                if isinstance(detail, dict)
                else "Provider proxy request failed"
            )
            raise ProviderProxyError(
                str(message or f"Provider proxy HTTP {response.status_code}"),
                code=(
                    str(detail.get("code"))
                    if isinstance(detail, dict) and detail.get("code")
                    else "provider_proxy_error"
                ),
                status_code=response.status_code,
                retryable=(
                    bool(detail.get("retryable"))
                    if isinstance(detail, dict)
                    else response.status_code >= 500
                ),
            )
        if not isinstance(payload, dict):
            raise ProviderProxyError("Provider proxy returned invalid JSON")
        return payload

    def normalize(self, prompt: str) -> StructuredResult:
        response = httpx.post(
            f"{self.proxy_url}/api/internal/providers/openai/normalize",
            headers=self._headers(),
            json={"prompt": prompt},
            timeout=300.0,
            follow_redirects=False,
        )
        payload = self._decode(response)
        return StructuredResult(
            value=payload["result"],
            request_id=payload.get("request_id"),
            usage=payload.get("usage"),
            model=str(payload.get("model") or self.planner_model),
        )

    def critique(self, bundle: dict[str, Any]) -> StructuredResult:
        response = httpx.post(
            f"{self.proxy_url}/api/internal/providers/openai/critic",
            headers=self._headers(),
            json={"bundle": bundle},
            timeout=300.0,
            follow_redirects=False,
        )
        payload = self._decode(response)
        return StructuredResult(
            value=payload["result"],
            request_id=payload.get("request_id"),
            usage=payload.get("usage"),
            model=str(payload.get("model") or self.planner_model),
        )

    def generate(
        self,
        *,
        prompt: str,
        references: list[bytes],
    ) -> GeneratedImage:
        files = [
            ("reference", (f"reference-{index}.png", value, "image/png"))
            for index, value in enumerate(references)
        ]
        response = httpx.post(
            f"{self.proxy_url}/api/internal/providers/openai/image",
            headers=self._headers(),
            data={"prompt": prompt},
            files=files,
            timeout=300.0,
            follow_redirects=False,
        )
        payload = self._decode(response)
        return GeneratedImage(
            value=base64.b64decode(payload["b64_json"]),
            request_id=payload.get("request_id"),
            usage=payload.get("usage"),
            model=str(payload.get("model") or self.image_model),
            revised_prompt=payload.get("revised_prompt"),
        )

    def transcribe(self, audio_path: str) -> str:
        with open(audio_path, "rb") as handle:
            response = httpx.post(
                f"{self.proxy_url}/api/internal/providers/openai/transcribe",
                headers=self._headers(),
                files={"audio": ("audio.wav", handle, "audio/wav")},
                timeout=300.0,
                follow_redirects=False,
            )
        return str(self._decode(response)["text"])

    def generate_video(
        self,
        *,
        prompt: str,
        negative_prompt: str,
        start_image: bytes,
        end_image: bytes | None,
        character_images: list[bytes],
        duration_seconds: int,
        seed: int,
    ) -> GeneratedVideo:
        files: list[tuple[str, tuple[str, bytes, str]]] = [
            ("start_image", ("start.png", start_image, "image/png"))
        ]
        if end_image is not None:
            files.append(("end_image", ("end.png", end_image, "image/png")))
        files.extend(
            (
                "character_reference",
                (f"character-{index}.png", value, "image/png"),
            )
            for index, value in enumerate(character_images[:3])
        )
        response = httpx.post(
            f"{self.proxy_url}/api/internal/providers/video",
            headers=self._headers(),
            data={
                "prompt": prompt,
                "negative_prompt": negative_prompt,
                "duration_seconds": str(duration_seconds),
                "seed": str(seed),
            },
            files=files,
            timeout=1800.0,
            follow_redirects=False,
        )
        if response.status_code >= 300:
            self._decode(response)
        return GeneratedVideo(
            value=response.content,
            request_id=response.headers.get("X-Provider-Request-Id"),
            model=response.headers.get("X-Provider-Model", self.model),
        )

    def video_adapter(self) -> ProxyVideoAdapter:
        return ProxyVideoAdapter(self)


class ProxyVideoAdapter:
    def __init__(self, proxy: DatabricksProviderProxy):
        self.proxy = proxy
        self.model = proxy.model
        self.provider_name = (
            "openai" if proxy.model.startswith("sora-") else "gemini"
        )

    def generate(self, **kwargs: Any) -> GeneratedVideo:
        return self.proxy.generate_video(**kwargs)
