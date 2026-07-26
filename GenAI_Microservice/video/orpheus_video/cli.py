from __future__ import annotations

import argparse
import base64
import os
from pathlib import Path
from typing import Any

from .adapters import CharacterServiceClient, DatabricksAppAuthenticator
from .jobs import DatabricksJobRunner, RecordingJobRunner
from .providers import GeminiVeoProvider, OpenAIProvider, OpenAISoraProvider
from .proxy import DatabricksProviderProxy
from .storage import WorkflowStore
from .telemetry import SparkDeltaObserver
from .workers import VideoWorkers
from .workflow import VideoWorkflowService, WorkflowError


def _load_secret(scope: str, key: str) -> str:
    try:
        from pyspark.dbutils import DBUtils
        from pyspark.sql import SparkSession

        spark = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
        return DBUtils(spark).secrets.get(scope=scope, key=key).strip()
    except Exception:  # noqa: BLE001 - DBUtils is absent outside Lakeflow
        from databricks.sdk import WorkspaceClient

        encoded = WorkspaceClient().secrets.get_secret(scope=scope, key=key).value
        if not encoded:
            raise RuntimeError(
                f"Secret {scope}/{key} is empty"
            ) from None
        return base64.b64decode(encoded).decode().strip()


def _common_parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--volume-root", required=True)
    parser.add_argument("--character-service-url", required=True)
    parser.add_argument("--character-service-app-name", required=True)
    parser.add_argument("--provider-proxy-url", default="")
    parser.add_argument("--provider-proxy-app-name", default="")
    parser.add_argument("--secret-scope", default="orpheus_video_secrets")
    parser.add_argument("--worker-token-key", default="worker_proxy_token")
    parser.add_argument("--assembly-job-id", type=int, default=0)
    parser.add_argument("--jobs-table", default="")
    parser.add_argument("--events-table", default="")
    parser.add_argument("--planner-model", default="gpt-5.6")
    parser.add_argument("--image-model", default="gpt-image-2")
    parser.add_argument("--transcription-model", default="gpt-4o-transcribe")
    parser.add_argument(
        "--video-provider", choices=("sora", "gemini"), default="sora"
    )
    parser.add_argument("--video-model", default="sora-2-pro")
    parser.add_argument("--video-size", default="1920x1080")
    parser.add_argument(
        "--video-use-input-reference",
        action="store_true",
        help="Use the approved first frame with Sora (non-human images only).",
    )
    return parser


def _runtime(args: argparse.Namespace) -> VideoWorkers:
    store = WorkflowStore(Path(args.volume_root))
    character_auth = DatabricksAppAuthenticator(
        args.character_service_app_name
    )
    characters = CharacterServiceClient(
        args.character_service_url,
        authenticator=character_auth,
    )
    jobs: Any
    if args.assembly_job_id:
        jobs = DatabricksJobRunner({"assemble": args.assembly_job_id})
    else:
        jobs = RecordingJobRunner()
    workflow = VideoWorkflowService(
        store=store,
        characters=characters,
        jobs=jobs,
        model_versions={
            "planner": args.planner_model,
            "image": args.image_model,
            "transcription": args.transcription_model,
            "video": args.video_model,
        },
        video_durations=(
            (20, 16, 12, 8, 4)
            if args.video_provider == "sora"
            else (8, 6, 4)
        ),
        state_observer=(
            SparkDeltaObserver(
                jobs_table=args.jobs_table,
                events_table=args.events_table,
            )
            if args.jobs_table and args.events_table
            else None
        ),
    )
    if args.provider_proxy_url:
        proxy = DatabricksProviderProxy(
            proxy_url=args.provider_proxy_url,
            app_name=args.provider_proxy_app_name,
            worker_token=_load_secret(
                args.secret_scope, args.worker_token_key
            ),
            video_model=args.video_model,
        )
        planner = proxy
        images = proxy
        transcriber = proxy
        videos = proxy.video_adapter()
    else:
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not openai_key:
            raise RuntimeError(
                "Direct local execution requires OPENAI_API_KEY"
            )
        planner = OpenAIProvider(
            api_key=openai_key,
            planner_model=args.planner_model,
            image_model=args.image_model,
            transcription_model=args.transcription_model,
        )
        images = planner
        transcriber = planner
        if args.video_provider == "sora":
            videos = OpenAISoraProvider(
                api_key=openai_key,
                model=args.video_model,
                size=args.video_size,
                use_input_reference=args.video_use_input_reference,
            )
        else:
            gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
            if not gemini_key:
                raise RuntimeError(
                    "Gemini video generation requires GEMINI_API_KEY"
                )
            videos = GeminiVeoProvider(
                api_key=gemini_key, model=args.video_model
            )
    return VideoWorkers(
        workflow=workflow,
        store=store,
        characters=characters,
        planner=planner,
        images=images,
        videos=videos,
        transcriber=transcriber,
        jobs=jobs,
    )


def preprocess_main() -> None:
    parser = _common_parser("Normalize a project and generate scene anchors")
    parser.add_argument("--operation", default="preprocess")
    parser.add_argument("--scene-id", default="")
    parser.add_argument("--asset-id", default="")
    parser.add_argument("--revision-request", default="")
    args = parser.parse_args()
    workers = _runtime(args)
    try:
        if args.operation == "revise_image":
            if not args.scene_id or not args.asset_id or not args.revision_request:
                parser.error(
                    "revise_image requires --scene-id, --asset-id, "
                    "and --revision-request"
                )
            workers.revise_image(
                args.job_id,
                args.scene_id,
                args.asset_id,
                Path(args.revision_request),
            )
        elif args.operation == "preprocess":
            workers.preprocess(args.job_id)
        else:
            parser.error(f"Unsupported operation {args.operation}")
    except Exception as error:
        if args.operation == "revise_image" and args.scene_id:
            workers.fail_scene(
                args.job_id,
                args.scene_id,
                "scene_image_revision_failed",
                error,
            )
        raise


def scene_main() -> None:
    parser = _common_parser("Generate and critic-review one approved scene")
    parser.add_argument("--scene-id", required=True)
    parser.add_argument("--manual-instruction", default="")
    args = parser.parse_args()
    workers = _runtime(args)
    try:
        workers.generate_scene_video(
            args.job_id,
            args.scene_id,
            manual_instruction=args.manual_instruction or None,
        )
    except WorkflowError as error:
        if error.code != "lakeflow_submission_uncertain":
            workers.fail_scene(
                args.job_id,
                args.scene_id,
                "scene_video_generation_failed",
                error,
            )
        raise
    except Exception as error:
        workers.fail_scene(
            args.job_id,
            args.scene_id,
            "scene_video_generation_failed",
            error,
        )
        raise


def assemble_main() -> None:
    parser = _common_parser("Assemble completed scene videos")
    args = parser.parse_args()
    workers = _runtime(args)
    try:
        workers.assemble_project(args.job_id)
    except Exception as error:
        workers.fail_job(args.job_id, "project_assembly_failed", error)
        raise
