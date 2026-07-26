from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Settings:
    api_key: str
    service_token: str
    volume_root: Path
    default_voice_id: str
    voice_map: dict[str, str]
    dialogue_model: str
    music_model: str
    music_prompt: str
    music_gain: float
    enable_music: bool

    @classmethod
    def from_env(cls) -> Settings:
        try:
            voice_map = json.loads(_env("ELEVENLABS_VOICE_MAP_JSON", "{}"))
        except json.JSONDecodeError as error:
            raise RuntimeError(
                "ELEVENLABS_VOICE_MAP_JSON must be valid JSON"
            ) from error
        if not isinstance(voice_map, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in voice_map.items()
        ):
            raise RuntimeError("ELEVENLABS_VOICE_MAP_JSON must map names to voice IDs")
        return cls(
            api_key=_env("ELEVENLABS_API_KEY"),
            service_token=_env("AUDIO_SERVICE_TOKEN"),
            volume_root=Path(
                _env("AUDIO_VOLUME_PATH", ".local-audio-volume")
            ).resolve(),
            default_voice_id=_env(
                "ELEVENLABS_DEFAULT_VOICE_ID",
                "JBFqnCBsd6RMkjVDRZzb",
            ),
            voice_map=voice_map,
            dialogue_model=_env("ELEVENLABS_DIALOGUE_MODEL", "eleven_v3"),
            music_model=_env("ELEVENLABS_MUSIC_MODEL", "music_v1"),
            music_prompt=_env(
                "ELEVENLABS_MUSIC_PROMPT",
                (
                    "Restrained instrumental cinematic underscore, emotionally "
                    "precise, no vocals, no recognizable melody, leave space "
                    "for dialogue."
                ),
            ),
            music_gain=float(_env("ELEVENLABS_MUSIC_GAIN", "0.16")),
            enable_music=_env("ELEVENLABS_ENABLE_MUSIC", "true").lower()
            in {"1", "true", "yes"},
        )


class RenderRequest(BaseModel):
    script: str = Field(min_length=1, max_length=10_000)
    music: bool = True


class DialogueLine(BaseModel):
    speaker: str
    text: str
    voice_id: str


VOICE_HEADER = re.compile(r"^\[VOICE\s+—\s+([^:]+):", re.IGNORECASE)
SCENE_HEADER = re.compile(r"^\[SCENE\s+", re.IGNORECASE)
SPEAKER_LINE = re.compile(r"^([^:\[\]]{1,80}):\s*(.+)$")


class ElevenLabsAudioRenderer:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
    ):
        self.settings = settings
        self.transport = transport

    def _headers(self) -> dict[str, str]:
        if not self.settings.api_key:
            raise RuntimeError("ELEVENLABS_API_KEY is not configured")
        return {"xi-api-key": self.settings.api_key}

    def _voice_id(self, speaker: str) -> str:
        return (
            self.settings.voice_map.get(speaker)
            or self.settings.voice_map.get(speaker.casefold())
            or self.settings.voice_map.get("Narrator")
            or self.settings.default_voice_id
        )

    def parse(self, script: str) -> list[DialogueLine]:
        lines: list[DialogueLine] = []
        current_speaker = "Narrator"
        for raw in script.splitlines():
            value = raw.strip()
            if not value:
                continue
            voice_match = VOICE_HEADER.match(value)
            if voice_match:
                continue
            if SCENE_HEADER.match(value):
                continue
            speaker_match = SPEAKER_LINE.match(value)
            if speaker_match:
                current_speaker = speaker_match.group(1).strip()
                value = speaker_match.group(2).strip()
            else:
                current_speaker = "Narrator"
            if value:
                lines.append(
                    DialogueLine(
                        speaker=current_speaker,
                        text=value,
                        voice_id=self._voice_id(current_speaker),
                    )
                )
        if not lines:
            raise ValueError("The cinematic audio script contains no spoken lines")
        if sum(len(item.text) for item in lines) > 2_000:
            raise ValueError(
                "The short-film dialogue exceeds the reliable 2,000-character "
                "Text to Dialogue limit"
            )
        return lines

    @staticmethod
    def _run(command: list[str]) -> None:
        result = subprocess.run(
            command,
            capture_output=True,
            check=False,
            text=True,
            timeout=600,
        )
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "Audio processing failed")

    @staticmethod
    def _duration(path: Path) -> float:
        ffprobe = shutil.which("ffprobe")
        if not ffprobe:
            raise RuntimeError("ffprobe is required for cinematic audio")
        result = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                path.as_posix(),
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=30,
        )
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "Audio probe failed")
        return float(result.stdout.strip())

    def _dialogue(
        self,
        lines: list[DialogueLine],
        target: Path,
    ) -> dict[str, str]:
        with httpx.Client(
            base_url="https://api.elevenlabs.io",
            timeout=600,
            transport=self.transport,
        ) as client:
            response = client.post(
                "/v1/text-to-dialogue",
                params={"output_format": "mp3_44100_128"},
                headers=self._headers(),
                json={
                    "inputs": [
                        {
                            "text": item.text,
                            "voice_id": item.voice_id,
                        }
                        for item in lines
                    ],
                    "model_id": self.settings.dialogue_model,
                },
            )
            response.raise_for_status()
            target.write_bytes(response.content)
        return {item.speaker: item.voice_id for item in lines}

    def _music(self, *, duration: float, target: Path) -> None:
        with httpx.Client(
            base_url="https://api.elevenlabs.io",
            timeout=900,
            transport=self.transport,
        ) as client:
            response = client.post(
                "/v1/music",
                params={"output_format": "mp3_44100_128"},
                headers=self._headers(),
                json={
                    "prompt": self.settings.music_prompt,
                    "music_length_ms": max(
                        3_000, min(600_000, round(duration * 1_000))
                    ),
                    "model_id": self.settings.music_model,
                    "force_instrumental": True,
                },
            )
            response.raise_for_status()
            target.write_bytes(response.content)

    @staticmethod
    def _timestamp(seconds: float) -> str:
        milliseconds = max(0, round(seconds * 1_000))
        hours, remainder = divmod(milliseconds, 3_600_000)
        minutes, remainder = divmod(remainder, 60_000)
        whole_seconds, milliseconds = divmod(remainder, 1_000)
        return f"{hours:02d}:{minutes:02d}:{whole_seconds:02d},{milliseconds:03d}"

    def _captions(
        self,
        lines: list[DialogueLine],
        duration: float,
        target: Path,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        weights = [max(1, len(item.text)) for item in lines]
        total = sum(weights)
        cursor = 0.0
        captions: list[dict[str, Any]] = []
        cue_sheet: list[dict[str, Any]] = []
        blocks: list[str] = []
        for index, (line, weight) in enumerate(
            zip(lines, weights, strict=True),
            start=1,
        ):
            end = (
                duration if index == len(lines) else cursor + duration * weight / total
            )
            captions.append(
                {
                    "speaker": line.speaker,
                    "text": line.text,
                    "start_seconds": round(cursor, 3),
                    "end_seconds": round(end, 3),
                }
            )
            cue_sheet.append(
                {
                    "at_seconds": round(cursor, 3),
                    "speaker": line.speaker,
                    "voice_id": line.voice_id,
                }
            )
            blocks.append(
                "\n".join(
                    [
                        str(index),
                        (f"{self._timestamp(cursor)} --> {self._timestamp(end)}"),
                        line.text,
                    ]
                )
            )
            cursor = end
        target.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
        return captions, cue_sheet

    def render(self, script: str, *, music: bool) -> dict[str, Any]:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg is required for cinematic audio")
        lines = self.parse(script)
        digest = hashlib.sha256(script.encode("utf-8")).hexdigest()[:12]
        job_id = f"audio-{digest}-{uuid.uuid4().hex[:8]}"
        output = self.settings.volume_root / job_id
        output.mkdir(parents=True, exist_ok=False)
        dialogue = output / "dialogue.mp3"
        voices = self._dialogue(lines, dialogue)
        dialogue_duration = self._duration(dialogue)
        final_mix = output / "final.mp3"
        has_music = bool(music and self.settings.enable_music)
        if has_music:
            score = output / "score.mp3"
            self._music(duration=dialogue_duration, target=score)
            self._run(
                [
                    ffmpeg,
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-i",
                    dialogue.as_posix(),
                    "-i",
                    score.as_posix(),
                    "-filter_complex",
                    (
                        f"[1:a]volume={self.settings.music_gain},"
                        f"atrim=duration={dialogue_duration:.3f}[music];"
                        "[0:a][music]amix=inputs=2:duration=first:"
                        "dropout_transition=0[aout]"
                    ),
                    "-map",
                    "[aout]",
                    "-c:a",
                    "libmp3lame",
                    "-b:a",
                    "192k",
                    final_mix.as_posix(),
                ]
            )
        else:
            shutil.copyfile(dialogue, final_mix)
        duration = self._duration(final_mix)
        captions_path = output / "captions.srt"
        captions, cue_sheet = self._captions(
            lines,
            duration,
            captions_path,
        )
        return {
            "job": job_id,
            "duration": round(duration, 3),
            "duration_seconds": round(duration, 3),
            "audio_url": f"/out/{job_id}/final.mp3",
            "srt_url": f"/out/{job_id}/captions.srt",
            "has_music": has_music,
            "voices": voices,
            "captions": captions,
            "cue_sheet": cue_sheet,
        }


def create_app(
    runtime: Settings | None = None,
    *,
    renderer: ElevenLabsAudioRenderer | None = None,
) -> FastAPI:
    settings = runtime or Settings.from_env()
    service = renderer or ElevenLabsAudioRenderer(settings)
    app = FastAPI(
        title="Orpheus Cinematic Audio",
        version="0.1.0",
    )

    def authorize(authorization: str | None) -> None:
        expected = settings.service_token
        if expected and authorization != f"Bearer {expected}":
            raise HTTPException(status_code=401, detail="Unauthorized")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "provider": "elevenlabs",
            "configured": bool(settings.api_key),
            "dialogue_model": settings.dialogue_model,
            "music_model": settings.music_model,
        }

    @app.post("/api/audio/render")
    def render(
        body: RenderRequest,
        authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    ) -> dict[str, Any]:
        authorize(authorization)
        try:
            return service.render(body.script, music=body.music)
        except httpx.HTTPStatusError as error:
            status_code = (
                503 if error.response.status_code in {429, 500, 502, 503} else 422
            )
            raise HTTPException(
                status_code=status_code,
                detail="ElevenLabs audio generation failed",
            ) from error
        except (OSError, RuntimeError, ValueError) as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

    @app.get("/out/{job_id}/{asset_name}")
    def asset(
        job_id: str,
        asset_name: str,
        authorization: Annotated[str | None, Header(alias="Authorization")] = None,
    ) -> FileResponse:
        authorize(authorization)
        if not re.fullmatch(r"audio-[a-f0-9]{12}-[a-f0-9]{8}", job_id):
            raise HTTPException(status_code=404, detail="Asset not found")
        if asset_name not in {"final.mp3", "captions.srt"}:
            raise HTTPException(status_code=404, detail="Asset not found")
        target = settings.volume_root / job_id / asset_name
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Asset not found")
        media_type = (
            "audio/mpeg" if asset_name.endswith(".mp3") else "application/x-subrip"
        )
        return FileResponse(target, media_type=media_type)

    return app


app = create_app()


def run() -> None:
    import uvicorn

    uvicorn.run(
        "orpheus_audio.api:app",
        host=_env("AUDIO_HOST", "0.0.0.0"),
        port=int(_env("AUDIO_PORT", "8003")),
    )
