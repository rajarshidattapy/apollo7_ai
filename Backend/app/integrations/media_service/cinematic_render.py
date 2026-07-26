from __future__ import annotations

import hashlib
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
