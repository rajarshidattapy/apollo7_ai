from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any
from uuid import UUID

from app.config import settings


class LocalCinematicRenderer:
    """Deterministic local renderer used for development and end-to-end tests.

    It deliberately renders slate-style footage rather than pretending to be a
    generative provider. The same timeline contract is consumed by paid media
    adapters in production.
    """

    palette = ("0x171717", "0x261210", "0x101923", "0x221c15", "0x151515")

    def __init__(self, root: str | Path | None = None):
        self.root = Path(root or settings.object_storage_local_path).resolve()

    def render(
        self,
        *,
        project_id: UUID,
        title: str,
        shots: list[dict[str, Any]],
    ) -> tuple[Path, dict[str, Any]]:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg is required for local cinematic rendering.")

        project_dir = self.root / "cinematic" / str(project_id)
        clip_dir = project_dir / "clips"
        clip_dir.mkdir(parents=True, exist_ok=True)

        clip_paths: list[Path] = []
        for index, shot in enumerate(shots, start=1):
            duration = max(0.5, float(shot["duration_seconds"]))
            clip_path = clip_dir / f"shot-{index:02d}.mp4"
            color = self.palette[(index - 1) % len(self.palette)]
            self._render_slate_clip(
                ffmpeg=ffmpeg,
                output=clip_path,
                color=color,
                duration=duration,
            )
            clip_paths.append(clip_path)

        concat_file = project_dir / "concat.txt"
        concat_file.write_text(
            "".join(f"file '{path.as_posix()}'\n" for path in clip_paths),
            encoding="utf-8",
        )
        master_path = project_dir / "master.mp4"
        process = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                concat_file.as_posix(),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                master_path.as_posix(),
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=180,
        )
        if process.returncode != 0:
            raise RuntimeError(process.stderr.strip() or "Final assembly failed.")

        checksum = hashlib.sha256(master_path.read_bytes()).hexdigest()
        return master_path, {
            "renderer": "local_cinematic_slate",
            "title": title,
            "sha256": checksum,
            "bytes": master_path.stat().st_size,
            "clip_count": len(clip_paths),
        }

    def render_still(
        self,
        *,
        project_id: UUID,
        entity_id: str,
        color: str,
    ) -> tuple[Path, dict[str, Any]]:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg is required for local reference rendering.")
        path = self._asset_path(
            project_id,
            "world",
            entity_id,
            ".png",
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        process = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=1280x720:r=1:d=1",
                "-frames:v",
                "1",
                path.as_posix(),
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=30,
        )
        if process.returncode != 0:
            raise RuntimeError(process.stderr.strip() or "Reference slate failed.")
        return path, self._metadata(path, renderer="local_reference_slate")

    def write_asset(
        self,
        *,
        project_id: UUID,
        category: str,
        name: str,
        suffix: str,
        content: bytes,
    ) -> tuple[Path, dict[str, Any]]:
        if not content:
            raise ValueError("Cannot store an empty production asset.")
        path = self._asset_path(project_id, category, name, suffix)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path, self._metadata(path, renderer="provider_asset")

    def conform_provider_master(
        self,
        *,
        project_id: UUID,
        source_video: Path,
        target_duration_seconds: float,
        narration_audio: Path | None = None,
    ) -> tuple[Path, dict[str, Any]]:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg is required for cinematic assembly.")
        if not source_video.is_file():
            raise FileNotFoundError(source_video)
        project_dir = self.root / "cinematic" / str(project_id)
        project_dir.mkdir(parents=True, exist_ok=True)
        master_path = project_dir / "master.mp4"
        duration = f"{target_duration_seconds:.3f}"
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            source_video.as_posix(),
        ]
        if narration_audio is not None:
            command += ["-i", narration_audio.as_posix()]
        source_has_audio = self._has_audio(source_video)
        if narration_audio is None and not source_has_audio:
            command += [
                "-f",
                "lavfi",
                "-i",
                f"anullsrc=channel_layout=stereo:sample_rate=48000:d={duration}",
            ]

        video_filter = (
            "scale=1920:1080:force_original_aspect_ratio=decrease,"
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:black,"
            f"fps=24,tpad=stop_mode=clone:stop_duration={duration},"
            f"trim=duration={duration},setpts=N/(24*TB)"
        )
        command += ["-map", "0:v:0", "-vf", video_filter]
        if narration_audio is not None and source_has_audio:
            command += [
                "-filter_complex",
                (
                    f"[0:a]volume=0.22,apad,atrim=duration={duration}[native];"
                    f"[1:a]volume=1.0,apad,atrim=duration={duration}[narration];"
                    "[native][narration]amix=inputs=2:duration=longest:"
                    "dropout_transition=0[aout]"
                ),
                "-map",
                "[aout]",
            ]
        elif narration_audio is not None:
            command += [
                "-map",
                "1:a:0",
                "-af",
                f"apad,atrim=duration={duration}",
            ]
        elif source_has_audio:
            command += [
                "-map",
                "0:a:0",
                "-af",
                f"apad,atrim=duration={duration}",
            ]
        else:
            command += [
                "-map",
                "1:a:0",
            ]
        command += [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            "-t",
            duration,
            master_path.as_posix(),
        ]
        process = subprocess.run(
            command,
            capture_output=True,
            check=False,
            text=True,
            timeout=300,
        )
        if process.returncode != 0:
            raise RuntimeError(process.stderr.strip() or "Provider assembly failed.")
        return master_path, {
            **self._metadata(master_path, renderer="provider_master_conform"),
            "target_duration_seconds": target_duration_seconds,
            "narration_mixed": narration_audio is not None,
            "native_audio_preserved": source_has_audio,
        }

    def render_audio_segment(
        self,
        *,
        project_id: UUID,
        source_audio: Path,
        scene_id: str,
        start_seconds: float,
        source_duration_seconds: float,
        target_duration_seconds: float,
    ) -> tuple[Path, dict[str, Any]]:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg is required for scene audio preparation.")
        if not source_audio.is_file():
            raise FileNotFoundError(source_audio)
        path = self._asset_path(
            project_id,
            "audio-scenes",
            scene_id,
            ".wav",
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        process = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                f"{start_seconds:.3f}",
                "-t",
                f"{source_duration_seconds:.3f}",
                "-i",
                source_audio.as_posix(),
                "-af",
                f"apad,atrim=duration={target_duration_seconds:.3f}",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                path.as_posix(),
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=120,
        )
        if process.returncode != 0:
            raise RuntimeError(
                process.stderr.strip() or "Scene audio preparation failed."
            )
        return path, {
            **self._metadata(path, renderer="scene_audio_segment"),
            "start_seconds": start_seconds,
            "source_duration_seconds": source_duration_seconds,
            "target_duration_seconds": target_duration_seconds,
        }

    def resolve_asset(self, storage_key: str) -> Path:
        path = (self.root / storage_key).resolve()
        if self.root not in path.parents or not path.is_file():
            raise FileNotFoundError(storage_key)
        return path

    def storage_key(self, path: Path) -> str:
        resolved = path.resolve()
        if self.root not in resolved.parents:
            raise ValueError("Production asset is outside object storage.")
        return resolved.relative_to(self.root).as_posix()

    def _asset_path(
        self,
        project_id: UUID,
        category: str,
        name: str,
        suffix: str,
    ) -> Path:
        safe_category = re.sub(r"[^a-z0-9_-]+", "-", category.lower()).strip("-")
        safe_name = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-")
        if not safe_category or not safe_name:
            raise ValueError("Production asset name is invalid.")
        if suffix not in {".png", ".jpg", ".jpeg", ".wav", ".mp3", ".mp4", ".srt"}:
            raise ValueError("Production asset suffix is not allowed.")
        return (
            self.root
            / "cinematic"
            / str(project_id)
            / safe_category
            / f"{safe_name}{suffix}"
        )

    @staticmethod
    def _metadata(path: Path, *, renderer: str) -> dict[str, Any]:
        return {
            "renderer": renderer,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "bytes": path.stat().st_size,
        }

    @staticmethod
    def _has_audio(path: Path) -> bool:
        ffprobe = shutil.which("ffprobe")
        if not ffprobe:
            return False
        process = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=index",
                "-of",
                "csv=p=0",
                path.as_posix(),
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=30,
        )
        return process.returncode == 0 and bool(process.stdout.strip())

    @staticmethod
    def _render_slate_clip(
        *,
        ffmpeg: str,
        output: Path,
        color: str,
        duration: float,
    ) -> None:
        process = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=1920x1080:r=24:d={duration:.3f}",
                "-f",
                "lavfi",
                "-i",
                f"anoisesrc=color=pink:amplitude=0.008:d={duration:.3f}:r=48000",
                "-shortest",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-ar",
                "48000",
                "-movflags",
                "+faststart",
                output.as_posix(),
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=120,
        )
        if process.returncode != 0:
            raise RuntimeError(process.stderr.strip() or "Shot slate render failed.")


local_cinematic_renderer = LocalCinematicRenderer()
