"""CLI: python -m pyxel [run|config|set-password]."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import logging
import sys
from pathlib import Path

from . import __version__, config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pyxel")
    parser.add_argument("--data", type=Path, default=None, help="data directory")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="cmd")
    run = sub.add_parser("run", help="start Pyxel (default)")
    run.add_argument("--backend", choices=["auto", "rgbmatrix", "preview"])
    cfg = sub.add_parser("config", help="show or change settings")
    cfg.add_argument("assignments", nargs="*", metavar="KEY=VALUE", help="e.g. matrix.rows=32")
    sub.add_parser("set-password", help="set the web UI admin password (reads stdin if piped)")
    args = parser.parse_args(argv)
    data_dir = args.data or config.default_data_dir()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.cmd == "config":
        settings = config.load(data_dir)
        for item in args.assignments:
            key, sep, value = item.partition("=")
            if not sep:
                parser.error(f"expected KEY=VALUE, got {item!r}")
            settings = config.set_value(settings, key, value)
        if args.assignments:
            config.save(data_dir, settings)
        print(settings.model_dump_json(indent=2, exclude={"password_hash"}))
        return 0

    if args.cmd == "set-password":
        from .web.auth import hash_password

        pw = getpass.getpass("New password: ") if sys.stdin.isatty() else sys.stdin.readline()
        pw = pw.rstrip("\n")
        if len(pw) < 6:
            print("password must have at least 6 characters", file=sys.stderr)
            return 1
        settings = config.load(data_dir)
        settings.password_hash = hash_password(pw)
        config.save(data_dir, settings)
        return 0

    from .app import App

    try:
        asyncio.run(App(data_dir, getattr(args, "backend", None)).run())
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
