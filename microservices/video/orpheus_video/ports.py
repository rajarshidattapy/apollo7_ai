from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .models import CharacterBinding, CharacterDependency


class CharacterGateway(Protocol):
    def inspect(self, binding: CharacterBinding) -> CharacterDependency: ...

    def fetch_asset(self, dependency: CharacterDependency, kind: str) -> bytes: ...


class JobRunner(Protocol):
    def submit(
        self,
        operation: str,
        parameters: dict[str, str],
        *,
        idempotency_token: str,
    ) -> int: ...

    def cancel(self, run_id: int) -> None: ...


@dataclass(frozen=True)
class GeneratedImage:
    value: bytes
    request_id: str | None
    usage: dict[str, Any] | None
    model: str
    revised_prompt: str | None = None


@dataclass(frozen=True)
class StructuredResult:
    value: dict[str, Any]
    request_id: str | None
    usage: dict[str, Any] | None
    model: str


@dataclass(frozen=True)
class GeneratedVideo:
    value: bytes
    request_id: str | None
    model: str
    metadata: dict[str, Any] | None = None


class Planner(Protocol):
    def normalize(self, project: dict[str, Any]) -> StructuredResult: ...

    def critique(self, bundle: dict[str, Any]) -> StructuredResult: ...


class ImageGenerator(Protocol):
    def generate(
        self,
        *,
        prompt: str,
        references: list[bytes],
    ) -> GeneratedImage: ...


@dataclass(frozen=True)
class VideoOperation:
    operation_name: str


class VideoGenerator(Protocol):
    def generate(
        self,
        *,
        prompt: str,
        negative_prompt: str,
        start_image: bytes,
        end_image: bytes | None,
        character_images: list[bytes],
        duration_seconds: int,
        seed: int,
    ) -> GeneratedVideo: ...


class Transcriber(Protocol):
    def transcribe(self, audio_path: str) -> str: ...
