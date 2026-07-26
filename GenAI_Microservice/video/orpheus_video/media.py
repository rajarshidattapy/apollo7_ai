from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps


class MediaValidationError(ValueError):
    pass


def ffmpeg_executable() -> str:
    configured = os.getenv("FFMPEG_BINARY", "").strip()
    if configured:
        return configured
    discovered = shutil.which("ffmpeg")
    if discovered:
        return discovered
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError) as error:
        raise RuntimeError(
            "ffmpeg is unavailable; install imageio-ffmpeg or set FFMPEG_BINARY"
        ) from error


def _duration_from_ffmpeg(path: str) -> float:
    process = subprocess.run(
        [ffmpeg_executable(), "-hide_banner", "-i", path, "-f", "null", "-"],
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    match = re.search(
        r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", process.stderr
    )
    if not match:
        raise MediaValidationError("Media duration is unavailable")
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def sanitize_reference_image(value: bytes, *, max_bytes: int) -> tuple[bytes, str]:
    if not value:
        raise MediaValidationError("Reference image is empty")
    if len(value) > max_bytes:
        raise MediaValidationError("Reference image exceeds the upload limit")
    try:
        with Image.open(io.BytesIO(value)) as source:
            source.verify()
        with Image.open(io.BytesIO(value)) as source:
            normalized = ImageOps.exif_transpose(source).convert("RGB")
            if max(normalized.size) > 4096:
                normalized.thumbnail((4096, 4096), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            normalized.save(output, format="PNG", optimize=True)
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise MediaValidationError(
            "Reference image is not a valid PNG or JPEG"
        ) from error
    return output.getvalue(), ".png"


def validate_audio(
    value: bytes,
    *,
    filename: str,
    max_bytes: int,
    expected_duration: float,
    tolerance_seconds: float = 0.25,
) -> tuple[str, str, float]:
    if not value:
        raise MediaValidationError("Audio file is empty")
    if len(value) > max_bytes:
        raise MediaValidationError("Audio file exceeds the upload limit")
    suffix = Path(filename).suffix.lower()
    allowed = {
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".m4a": "audio/mp4",
        ".aac": "audio/aac",
        ".flac": "audio/flac",
    }
    mime_type = allowed.get(suffix)
    if mime_type is None:
        raise MediaValidationError(
            "Audio must be WAV, MP3, M4A, AAC, or FLAC"
        )
    with tempfile.NamedTemporaryFile(suffix=suffix) as handle:
        handle.write(value)
        handle.flush()
        duration = _duration_from_ffmpeg(handle.name)
    if abs(duration - expected_duration) > tolerance_seconds:
        raise MediaValidationError(
            "Audio duration must match the scene within 250 milliseconds"
        )
    return suffix, mime_type, duration


def run_ffmpeg(arguments: list[str], *, timeout: int = 600) -> None:
    process = subprocess.run(
        [
            ffmpeg_executable(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            *arguments,
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=timeout,
    )
    if process.returncode != 0:
        raise RuntimeError(process.stderr.strip() or "ffmpeg failed")


def probe_video(path: Path) -> dict:
    duration = _duration_from_ffmpeg(path.as_posix())
    process = subprocess.run(
        [
            ffmpeg_executable(),
            "-hide_banner",
            "-i",
            path.as_posix(),
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    video_match = re.search(
        r"Video:.*?(\d{2,4})x(\d{2,4}).*?(\d+(?:\.\d+)?) fps",
        process.stderr,
    )
    has_audio = "Audio:" in process.stderr
    streams: list[dict] = []
    if video_match:
        width, height, fps = video_match.groups()
        streams.append(
            {
                "codec_type": "video",
                "width": int(width),
                "height": int(height),
                "fps": float(fps),
            }
        )
    if has_audio:
        streams.append({"codec_type": "audio"})
    return {"format": {"duration": duration}, "streams": streams}
