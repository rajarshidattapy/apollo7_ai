#!/usr/bin/env python3
from __future__ import annotations

import json
import os

from tribe_service.config import Settings
from tribe_service.runtime import TribeRuntime


def main() -> None:
    os.environ.setdefault("TRIBE_API_KEY", "warmup-only-not-an-api-key")
    settings = Settings.from_env()
    runtime = TribeRuntime(settings)
    runtime.initialize()
    print(
        json.dumps(
            {
                "status": "ready",
                "model": settings.model_name,
                "device": settings.device,
                "gpu": runtime.gpu_name,
                "cache_dir": str(settings.cache_dir),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
