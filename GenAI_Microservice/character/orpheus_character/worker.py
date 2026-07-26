from __future__ import annotations

import argparse
import asyncio
import base64
import os
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any

from .costs import summarize_costs
from .imaging import GRID_ORDER, assemble_grid
from .models import utc_now_iso
from .openai_images import (
    GenerationFailed,
    OpenAIImageGenerator,
    local_event,
)
from .openai_proxy import DatabricksAppImageProxy
from .prompts import NORMALIZATION_PROMPT, angle_prompt
from .storage import (
    JobPaths,
    asset_metadata,
    atomic_write_bytes,
    atomic_write_json,
    read_json,
)
from .telemetry import DeltaTelemetrySink

ANCHORS = {
    "right": (("front",), ("front",)),
    "back": (("front",), ("front",)),
    "left": (("front",), ("front",)),
}
DIAGONALS = {
    "front_right": (("front", "right"), ("front", "right")),
    "back_right": (("right", "back"), ("right", "back")),
    "back_left": (("back", "left"), ("back", "left")),
    "front_left": (("left", "front"), ("left", "front")),
}


def _load_secret(scope: str, key: str) -> str:
    try:
        from pyspark.dbutils import DBUtils
        from pyspark.sql import SparkSession

        spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
        return DBUtils(spark).secrets.get(scope=scope, key=key).strip()
    except Exception:  # noqa: BLE001 - DBUtils is absent outside Spark tasks
        from databricks.sdk import WorkspaceClient

        encoded = WorkspaceClient().secrets.get_secret(scope=scope, key=key).value
        if not encoded:
            raise RuntimeError(f"Secret {scope}/{key} is empty")
        return base64.b64decode(encoded).decode("utf-8").strip()


def _load_openai_key(scope: str, key: str) -> str:
    direct = os.getenv("OPENAI_API_KEY", "").strip()
    return direct or _load_secret(scope, key)


class CharacterWorker:
    def __init__(
        self,
        args: argparse.Namespace,
        sink: Any | None = None,
        generator: Any | None = None,
    ):
        self.args = args
        self.paths = JobPaths(Path(args.volume_root), args.created_date, args.job_id)
        self.sink = sink or DeltaTelemetrySink(args.jobs_table, args.events_table)
        self.events: list[dict[str, Any]] = []
        self.request = read_json(self.paths.request)
        if generator is not None:
            self.generator = generator
        elif getattr(args, "openai_proxy_url", ""):
            proxy = DatabricksAppImageProxy(
                proxy_url=args.openai_proxy_url,
                proxy_app_name=getattr(args, "openai_proxy_app_name", "") or "",
                proxy_token=_load_secret(
                    args.secret_scope,
                    getattr(args, "proxy_token_key", "worker_proxy_token"),
                ),
            )
            self.generator = OpenAIImageGenerator(
                api_key="proxied-through-databricks-app",
                model=args.model,
                attempts=args.attempts,
                client=proxy,
            )
        else:
            self.generator = OpenAIImageGenerator(
                api_key=_load_openai_key(args.secret_scope, args.secret_key),
                model=args.model,
                attempts=args.attempts,
            )
        self._event_lock = asyncio.Lock()

    async def record(self, event: dict[str, Any]) -> None:
        async with self._event_lock:
            self.sink.upsert_event(event)
            self.events.append(event)
            self.request.update(
                {
                    "events": self.events,
                    "costs": summarize_costs(self.events),
                    "updated_at": utc_now_iso(),
                }
            )
            atomic_write_json(self.paths.request, self.request)

    def job_row(
        self,
        *,
        status: str,
        stage: str,
        missing_angles: list[str] | None = None,
        assets: dict[str, Any] | None = None,
        error: dict[str, Any] | None = None,
        completed_at: str | None = None,
    ) -> dict[str, Any]:
        summary = summarize_costs(self.events)
        return {
            "job_id": self.args.job_id,
            "run_id": self.args.run_id,
            "idempotency_key_hash": self.request.get("idempotency_key_hash"),
            "status": status,
            "stage": stage,
            "created_at": self.request["created_at"],
            "updated_at": utc_now_iso(),
            "completed_at": completed_at,
            "deleted_at": None,
            "model": self.args.model,
            "quality": "medium",
            "prompt_version": self.args.prompt_version,
            "source_sha256": self.request["source_sha256"],
            "job_root": self.paths.root.as_posix(),
            "asset_paths": assets,
            "missing_angles": missing_angles or [],
            "openai_estimated_usd": summary["openai_estimated_usd"],
            "error": error,
        }

    def update_stage(self, stage: str) -> None:
        self.request.update(
            {
                "run_id": self.args.run_id,
                "status": "running",
                "stage": stage,
                "updated_at": utc_now_iso(),
            }
        )
        atomic_write_json(self.paths.request, self.request)
        self.sink.upsert_job(self.job_row(status="running", stage=stage))

    async def _generate_angle(
        self,
        *,
        angle: str,
        image_paths: dict[str, Path],
        reference_names: tuple[str, ...],
        reference_roles: tuple[str, ...],
        temporary_root: Path,
    ) -> tuple[str, bytes | None, dict[str, Any] | None]:
        usable = [
            (name, role)
            for name, role in zip(reference_names, reference_roles, strict=True)
            if name in image_paths
        ]
        if not usable:
            usable = [("front", "front")]
        try:
            value = await self.generator.edit(
                job_id=self.args.job_id,
                run_id=self.args.run_id,
                operation="generate_angle",
                angle=angle,
                references=[image_paths[name] for name, _ in usable],
                prompt=angle_prompt(angle, tuple(role for _, role in usable)),
                record=self.record,
            )
            output = temporary_root / f"{angle}.png"
            output.write_bytes(value)
            image_paths[angle] = output
            return angle, value, None
        except GenerationFailed as error:
            return angle, None, error.public_error

    async def run(self) -> dict[str, Any]:
        self.paths.root.mkdir(parents=True, exist_ok=True)
        missing_angles: list[str] = []
        angle_errors: dict[str, Any] = {}
        images: dict[str, bytes | None] = {}
        completed_at: str | None = None

        try:
            with tempfile.TemporaryDirectory(
                prefix=f"character-{self.args.job_id}-"
            ) as temporary:
                temporary_root = Path(temporary)
                source = temporary_root / "source.png"
                shutil.copyfile(self.paths.source, source)
                image_paths: dict[str, Path] = {"source": source}

                self.update_stage("normalizing")
                front = await self.generator.edit(
                    job_id=self.args.job_id,
                    run_id=self.args.run_id,
                    operation="normalize",
                    angle="front",
                    references=[source],
                    prompt=NORMALIZATION_PROMPT,
                    record=self.record,
                )
                front_path = temporary_root / "front.png"
                front_path.write_bytes(front)
                image_paths["front"] = front_path
                images["front"] = front
                atomic_write_bytes(self.paths.normalized, front)

                self.update_stage("generating_anchors")
                anchor_results = await asyncio.gather(
                    *[
                        self._generate_angle(
                            angle=angle,
                            image_paths=image_paths,
                            reference_names=references,
                            reference_roles=roles,
                            temporary_root=temporary_root,
                        )
                        for angle, (references, roles) in ANCHORS.items()
                    ]
                )
                for angle, value, error in anchor_results:
                    images[angle] = value
                    if value is None:
                        missing_angles.append(angle)
                        angle_errors[angle] = error

                self.update_stage("generating_diagonals")
                semaphore = asyncio.Semaphore(self.args.concurrency)

                async def limited(
                    angle: str,
                    references: tuple[str, ...],
                    roles: tuple[str, ...],
                ) -> tuple[str, bytes | None, dict[str, Any] | None]:
                    async with semaphore:
                        return await self._generate_angle(
                            angle=angle,
                            image_paths=image_paths,
                            reference_names=references,
                            reference_roles=roles,
                            temporary_root=temporary_root,
                        )

                diagonal_results = await asyncio.gather(
                    *[
                        limited(angle, references, roles)
                        for angle, (references, roles) in DIAGONALS.items()
                    ]
                )
                for angle, value, error in diagonal_results:
                    images[angle] = value
                    if value is None:
                        missing_angles.append(angle)
                        angle_errors[angle] = error

                self.update_stage("assembling_grid")
                grid_started = time.perf_counter()
                grid = assemble_grid({angle: images.get(angle) for angle in GRID_ORDER})
                atomic_write_bytes(self.paths.grid, grid)
                await self.record(
                    local_event(
                        job_id=self.args.job_id,
                        run_id=self.args.run_id,
                        operation="assemble_grid",
                        latency_ms=round((time.perf_counter() - grid_started) * 1000),
                        byte_count=len(grid),
                    )
                )

                completed_at = utc_now_iso()
                status = "completed_with_warnings" if missing_angles else "completed"
                assets = {
                    "source": asset_metadata(self.paths.source),
                    "normalized": asset_metadata(self.paths.normalized),
                    "angle_grid": asset_metadata(self.paths.grid),
                }
                manifest = {
                    "schema_version": 1,
                    "job_id": self.args.job_id,
                    "run_id": self.args.run_id,
                    "status": status,
                    "stage": "completed",
                    "created_at": self.request["created_at"],
                    "updated_at": completed_at,
                    "completed_at": completed_at,
                    "model": self.args.model,
                    "quality": "medium",
                    "prompt_version": self.args.prompt_version,
                    "missing_angles": missing_angles,
                    "angle_errors": angle_errors,
                    "assets": assets,
                    "events": self.events,
                    "costs": summarize_costs(self.events),
                    "error": None,
                }
                atomic_write_json(self.paths.manifest, manifest)
                self.sink.upsert_job(
                    self.job_row(
                        status=status,
                        stage="completed",
                        missing_angles=missing_angles,
                        assets=assets,
                        completed_at=completed_at,
                    )
                )
                return manifest
        except Exception as error:
            self.paths.normalized.unlink(missing_ok=True)
            self.paths.grid.unlink(missing_ok=True)
            completed_at = utc_now_iso()
            public_error = (
                error.public_error
                if isinstance(error, GenerationFailed)
                else {
                    "type": type(error).__name__,
                    "message": "The character generation job failed.",
                }
            )
            manifest = {
                "schema_version": 1,
                "job_id": self.args.job_id,
                "run_id": self.args.run_id,
                "status": "failed",
                "stage": "failed",
                "created_at": self.request["created_at"],
                "updated_at": completed_at,
                "completed_at": completed_at,
                "model": self.args.model,
                "quality": "medium",
                "prompt_version": self.args.prompt_version,
                "missing_angles": [],
                "assets": {"source": asset_metadata(self.paths.source)},
                "events": self.events,
                "costs": summarize_costs(self.events),
                "error": public_error,
            }
            atomic_write_json(self.paths.manifest, manifest)
            self.sink.upsert_job(
                self.job_row(
                    status="failed",
                    stage="failed",
                    error=public_error,
                    completed_at=completed_at,
                )
            )
            raise


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description="Generate a normalized character angle grid"
    )
    value.add_argument("--job-id", required=True)
    value.add_argument("--run-id", required=True, type=int)
    value.add_argument("--created-date", required=True)
    value.add_argument("--volume-root", required=True)
    value.add_argument("--jobs-table", required=True)
    value.add_argument("--events-table", required=True)
    value.add_argument("--model", required=True)
    value.add_argument("--prompt-version", required=True)
    value.add_argument("--secret-scope", required=True)
    value.add_argument("--secret-key", required=True)
    value.add_argument("--openai-proxy-url", default="")
    value.add_argument("--openai-proxy-app-name", default="")
    value.add_argument("--proxy-token-key", default="worker_proxy_token")
    value.add_argument("--attempts", type=int, default=3)
    value.add_argument("--concurrency", type=int, default=3)
    return value


def _run_async(factory: Callable[[], Coroutine[Any, Any, Any]]) -> Any:
    """Run a coroutine from both normal Python and Lakeflow's IPython event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(factory())

    results: list[Any] = []
    errors: list[BaseException] = []

    def target() -> None:
        try:
            results.append(asyncio.run(factory()))
        except BaseException as error:  # noqa: BLE001 - propagate worker failure
            errors.append(error)

    thread = threading.Thread(target=target, name="character-worker", daemon=False)
    thread.start()
    thread.join()
    if errors:
        raise errors[0]
    return results[0]


def main() -> None:
    args = parser().parse_args()
    _run_async(lambda: CharacterWorker(args).run())


if __name__ == "__main__":
    main()
