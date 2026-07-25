"""Submit the Old Kind Man fixture to the video workflow API.

This is a development smoke client, not a renderer. Production generation,
credentials, retries, and state transitions belong to the video microservice.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parent
DEFAULT_REQUEST = ROOT / "video" / "examples" / "old_kind_man_request.json"
TERMINAL_STATUSES = {"completed", "failed", "cancelled", "needs_attention"}
REVIEW_STATUSES = {"awaiting_scene_approval", *TERMINAL_STATUSES}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Submit and optionally poll the Old Kind Man API fixture."
    )
    parser.add_argument(
        "--api-url",
        default=os.getenv("VIDEO_API_URL", "http://127.0.0.1:8004"),
        help="Video App base URL.",
    )
    parser.add_argument(
        "--request",
        type=Path,
        default=DEFAULT_REQUEST,
        help="CreateVideoJobRequest JSON file.",
    )
    parser.add_argument(
        "--token-env",
        default="DATABRICKS_TOKEN",
        help="Environment variable containing the M2M bearer token.",
    )
    parser.add_argument(
        "--idempotency-key",
        default="",
        help="Stable create key. Defaults to a new smoke-test UUID.",
    )
    parser.add_argument(
        "--character-job",
        action="append",
        default=[],
        metavar="CHARACTER_ID=JOB_ID",
        help="Override a placeholder character job. May be repeated.",
    )
    parser.add_argument(
        "--poll",
        action="store_true",
        help="Poll until images need review or the workflow is terminal.",
    )
    parser.add_argument("--poll-interval", type=float, default=3.0)
    parser.add_argument("--timeout", type=float, default=3600.0)
    return parser


def _overrides(values: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        character_id, separator, job_id = value.partition("=")
        if not separator or not character_id.strip() or not job_id.strip():
            raise ValueError(
                f"Invalid --character-job {value!r}; expected CHARACTER_ID=JOB_ID"
            )
        result[character_id.strip()] = job_id.strip()
    return result


def _load_request(path: Path, overrides: dict[str, str]) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    for binding in value.get("character_bindings", []):
        replacement = overrides.get(str(binding.get("character_id", "")))
        if replacement:
            binding["character_job_id"] = replacement
    return value


def _headers(token: str, idempotency_key: str | None = None) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    return headers


def _print(value: Any) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=False))


def _poll(
    client: httpx.Client,
    *,
    status_url: str,
    token: str,
    interval: float,
    timeout: float,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    etag = ""
    last_stage = ""
    while time.monotonic() < deadline:
        headers = _headers(token)
        if etag:
            headers["If-None-Match"] = etag
        response = client.get(status_url, headers=headers)
        if response.status_code == 304:
            time.sleep(interval)
            continue
        response.raise_for_status()
        etag = response.headers.get("ETag", etag)
        state = response.json()
        stage = f"{state.get('status')}:{state.get('stage')}"
        if stage != last_stage:
            progress = state.get("progress", {})
            print(
                f"{stage} "
                f"({progress.get('scenes_completed', 0)}/"
                f"{progress.get('scenes_total', 0)} scenes complete)",
                file=sys.stderr,
            )
            last_stage = stage
        if state.get("status") in REVIEW_STATUSES:
            return state
        retry_after = float(response.headers.get("Retry-After", interval))
        time.sleep(max(interval, retry_after))
    raise TimeoutError(f"Polling exceeded {timeout:.0f} seconds")


def main() -> int:
    args = _parser().parse_args()
    try:
        body = _load_request(args.request, _overrides(args.character_job))
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Request error: {error}", file=sys.stderr)
        return 2

    token = os.getenv(args.token_env, "").strip()
    key = args.idempotency_key or f"old-kind-man-smoke-{uuid.uuid4()}"
    with httpx.Client(
        base_url=args.api_url.rstrip("/"),
        follow_redirects=True,
        timeout=httpx.Timeout(60.0, read=300.0),
    ) as client:
        response = client.post(
            "/v1/video-jobs",
            headers={
                **_headers(token, key),
                "Content-Type": "application/json",
            },
            json=body,
        )
        if response.is_error:
            print(response.text, file=sys.stderr)
            return 1
        accepted = response.json()
        _print(accepted)
        if not args.poll:
            return 0
        final = _poll(
            client,
            status_url=str(accepted["status_url"]),
            token=token,
            interval=args.poll_interval,
            timeout=args.timeout,
        )
        _print(final)
        return 1 if final.get("status") == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
