#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Submit a video to TRIBE critic")
    parser.add_argument("base_url")
    parser.add_argument("video", type=Path)
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--poll-seconds", type=float, default=3.0)
    args = parser.parse_args()

    metadata = (
        json.loads(args.metadata.read_text(encoding="utf-8"))
        if args.metadata
        else {}
    )
    headers = {"X-API-Key": args.api_key}
    base_url = args.base_url.rstrip("/")
    with args.video.open("rb") as handle:
        response = httpx.post(
            f"{base_url}/v1/critic/jobs",
            headers=headers,
            files={"video": (args.video.name, handle, "video/mp4")},
            data={"metadata_json": json.dumps(metadata)},
            timeout=300,
        )
    response.raise_for_status()
    accepted = response.json()
    job_id = accepted["job_id"]
    print(f"job_id={job_id}")

    while True:
        status_response = httpx.get(
            f"{base_url}/v1/critic/jobs/{job_id}",
            headers=headers,
            timeout=30,
        )
        status_response.raise_for_status()
        job = status_response.json()
        progress = job["progress"]
        print(
            f"{job['status']}: {progress['stage']} "
            f"({progress['percent']:.1f}%)"
        )
        if job["status"] == "succeeded":
            result = job["result"]
            rendered = json.dumps(result, indent=2)
            if args.output:
                args.output.write_text(rendered + "\n", encoding="utf-8")
                print(f"saved={args.output}")
            else:
                print(rendered)
            return
        if job["status"] == "failed":
            raise SystemExit(json.dumps(job["error"], indent=2))
        time.sleep(args.poll_seconds)


if __name__ == "__main__":
    main()
