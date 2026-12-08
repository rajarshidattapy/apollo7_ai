from __future__ import annotations

import json
import math
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class MediaError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class VideoProbe:
    duration_seconds: float
    width: int
    height: int
    fps: float
    codec: str


def require_media_tools() -> None:
    missing = [name for name in ("ffmpeg", "ffprobe") if shutil.which(name) is None]
    if missing:
        raise RuntimeError("Missing required media tools: " + ", ".join(missing))


def probe_video(path: Path, *, max_duration_seconds: float) -> VideoProbe:
    completed = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    if completed.returncode != 0:
        raise MediaError(
            "invalid_video",
            f"ffprobe could not read the uploaded video: {completed.stderr[-500:]}",
        )
    try:
        payload: dict[str, Any] = json.loads(completed.stdout)
        stream = next(
            item
            for item in payload.get("streams", [])
            if item.get("codec_type") == "video"
        )
        duration = float(
            payload.get("format", {}).get("duration")
            or stream.get("duration")
            or 0
        )
        width = int(stream["width"])
        height = int(stream["height"])
        fps = _parse_rate(
            stream.get("avg_frame_rate") or stream.get("r_frame_rate")
        )
        codec = str(stream.get("codec_name") or "unknown")
    except (
        KeyError,
        StopIteration,
        TypeError,
        ValueError,
        json.JSONDecodeError,
    ) as exc:
        raise MediaError(
            "invalid_video_metadata",
            "The upload does not contain a readable video stream.",
        ) from exc
    if not math.isfinite(duration) or duration <= 0:
        raise MediaError("invalid_video_duration", "Video duration must be positive.")
    if duration > max_duration_seconds + 0.05:
        raise MediaError(
            "video_too_long",
            (
                f"Video is {duration:.2f}s; the configured maximum is "
                f"{max_duration_seconds:.2f}s."
            ),
        )
    if width <= 0 or height <= 0 or fps <= 0:
        raise MediaError(
            "invalid_video_metadata",
            "Video dimensions and frame rate must be positive.",
        )
    return VideoProbe(
        duration_seconds=duration,
        width=width,
        height=height,
        fps=fps,
        codec=codec,
    )


def window_offsets(duration_seconds: float, clip_seconds: float) -> list[float]:
    """Return full-length sequential windows, overlapping only the final remainder."""
    if duration_seconds <= 0 or clip_seconds <= 0:
        raise ValueError("duration_seconds and clip_seconds must be positive")
    if duration_seconds <= clip_seconds:
        return [0.0]
    count = math.ceil(duration_seconds / clip_seconds)
    max_start = duration_seconds - clip_seconds
    return [min(index * clip_seconds, max_start) for index in range(count)]


def make_clip(
    source: Path,
    destination: Path,
    *,
    offset_seconds: float,
    duration_seconds: float,
    fps: int,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    completed = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{offset_seconds:.3f}",
            "-i",
            str(source),
            "-t",
            f"{duration_seconds:.3f}",
            "-an",
            "-vf",
            f"fps={fps},scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-threads",
            "4",
            str(destination),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    if completed.returncode != 0:
        raise MediaError(
            "video_preprocessing_failed",
            f"ffmpeg failed to prepare a model clip: {completed.stderr[-1000:]}",
        )


def _parse_rate(value: Any) -> float:
    text = str(value or "0")
    if "/" in text:
        numerator, denominator = text.split("/", 1)
        divisor = float(denominator)
        return float(numerator) / divisor if divisor else 0.0
    return float(text)
