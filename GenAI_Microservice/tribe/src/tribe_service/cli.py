from __future__ import annotations

import os


def main() -> None:
    import uvicorn

    uvicorn.run(
        "tribe_service.main:app",
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
        workers=int(os.getenv("UVICORN_WORKERS", "1")),
        log_level=os.getenv("TRIBE_LOG_LEVEL", "INFO").lower(),
    )


if __name__ == "__main__":
    main()
