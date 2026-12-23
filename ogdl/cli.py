"""Command line entry point."""

import argparse
import logging
import os
from pathlib import Path

from ogdl.config import data_dir
from ogdl.sources import SOURCES
from ogdl.store import Store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ogdl", description="Open Gov Data Layer")
    commands = parser.add_subparsers(dest="command", required=True)

    collect = commands.add_parser("collect", help="fetch sources and store what changed")
    collect.add_argument("--source", action="append", choices=sorted(SOURCES), help="repeatable, default all")
    collect.add_argument("--cadence", help="only sources with this cadence, for example daily")
    collect.add_argument("--full", action="store_true", help="take a full snapshot even if one is not due")

    collect.add_argument(
        "--accept-removals",
        action="store_true",
        help="store a full snapshot even if many records are gone, after checking that they really are",
    )

    status = commands.add_parser("status", help="show the health of each source")
    status.add_argument("--check", action="store_true", help="exit with an error if any source is stale")
    rebuild = commands.add_parser("rebuild", help="replay the raw files into a new folder")
    rebuild.add_argument("target", type=Path)
    serve = commands.add_parser("serve", help="run the HTTP API")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("mcp", help="run the MCP server over stdio")
    commands.add_parser("pull", help="download published tables from Hugging Face")
    commands.add_parser("push", help="upload new data to Hugging Face")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("ogdl").setLevel(os.environ.get("OGDL_LOG", "INFO"))
    store = Store(data_dir())

    if args.command == "collect":
        from ogdl.collect import collect as run

        chosen = [SOURCES[name] for name in args.source or SOURCES]
        chosen = [s for s in chosen if args.cadence in (None, s.cadence)]
        # Every source runs; a non-zero exit afterwards makes the failure visible in the job.
        return int(any(f.status == "error" for f in run(chosen, store, args.full, args.accept_removals)))
    if args.command == "status":
        from ogdl.query import Layer

        sources = Layer(store).list_sources()["sources"]
        for source in sources:
            health = source["health"]
            last = health["last_success"]
            print(
                f"{source['source']:<16} {health['records']:>7} records  "
                f"last success {f'{last:%Y-%m-%d %H:%M} UTC' if last else 'never'}  "
                f"error streak {health['error_streak']}{'  STALE' if health['stale'] else ''}"
            )
        return int(args.check and any(s["health"]["stale"] for s in sources))
    if args.command == "rebuild":
        from ogdl.collect import rebuild as replay

        print(f"replayed {replay(store, Store(args.target), SOURCES)} fetches into {args.target}")
    elif args.command == "serve":
        import uvicorn

        from ogdl.api import create_app

        uvicorn.run(create_app(), host="127.0.0.1", port=args.port)
    elif args.command == "mcp":
        from ogdl.mcp_server import create_server

        create_server().run()
    else:
        from ogdl import publish

        getattr(publish, args.command)(store)
    return 0
