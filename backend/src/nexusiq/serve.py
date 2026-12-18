"""Cross-platform FastAPI/Uvicorn launcher ensuring SelectorEventLoop on Windows for psycopg."""

from __future__ import annotations

import argparse
import asyncio
import sys

import uvicorn


def selector_loop_factory(_use_subprocess: bool = False) -> asyncio.AbstractEventLoop:
    """Return a SelectorEventLoop instance for uvicorn custom --loop usage on Windows."""
    return asyncio.SelectorEventLoop()


def main() -> None:
    """Run SentraOps FastAPI server with psycopg-compatible event loop."""
    parser = argparse.ArgumentParser(description="Run SentraOps FastAPI server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    config = uvicorn.Config(
        "nexusiq.main:app",
        host=args.host,
        port=args.port,
        log_level="info",
    )
    server = uvicorn.Server(config)
    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(server.serve())


if __name__ == "__main__":
    main()
