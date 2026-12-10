"""Command line entry point: ``python -m rateriq`` starts the web rater."""

from __future__ import annotations

import argparse

import uvicorn


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="rateriq", description="Run the RaterIQ liability pricing rater.")
    parser.add_argument("--host", default="127.0.0.1", help="Interface to bind (use 0.0.0.0 inside containers).")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on.")
    parser.add_argument("--reload", action="store_true", help="Auto-reload on code changes (development).")
    args = parser.parse_args(argv)
    uvicorn.run("rateriq.web.app:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
