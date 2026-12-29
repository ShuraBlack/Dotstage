"""CLI: python -m dotstage [run|config|set-password]."""

from __future__ import annotations

import argparse
import asyncio
import faulthandler
import getpass
import json
import logging
import sys
import tempfile
from pathlib import Path

from . import __version__, config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dotstage")
    parser.add_argument("--data", type=Path, default=None, help="data directory")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="cmd")
    run = sub.add_parser("run", help="start Dotstage (default)")
    run.add_argument("--backend", choices=["auto", "rgbmatrix", "preview"])
    run.add_argument("--mods", type=Path, action="append", default=[],
                     help="extra mod folder for development (repeatable)")
    cfg = sub.add_parser("config", help="show or change settings")
    cfg.add_argument("assignments", nargs="*", metavar="KEY=VALUE", help="e.g. matrix.rows=32")
    sub.add_parser("set-password", help="set the web UI admin password (reads stdin if piped)")
    upd = sub.add_parser("update", help="self-update (root; normally run by dotstage-update.service)")
    upd.add_argument("action", nargs="?", default="run", choices=["run", "check", "apply", "rollback"],
                     help="run = handle a pending request from the web UI, else follow auto_update")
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
        # logs out every browser: the app makes a new key at its start
        (data_dir / "session.key").unlink(missing_ok=True)
        print("Password set. Restart Dotstage now (sudo systemctl restart dotstage): until then the old "
              "password and logins still work, and saving settings in the web UI would bring the old one back.")
        return 0

    if args.cmd == "update":
        from .updater import Updater

        updater = Updater(data_dir)
        getattr(updater, args.action)()
        if args.action == "check":
            from .updater import read_status

            print(json.dumps(read_status(data_dir), indent=2))
        return 0

    faulthandler.enable()  # crash or systemd's watchdog (SIGABRT): every thread's stack goes to the log
    from .app import App

    try:
        app = App(data_dir, getattr(args, "backend", None), getattr(args, "mods", None))
        tempfile.tempdir = str(data_dir)  # big uploads wait there: /tmp can be RAM on a Pi
        asyncio.run(app.run())
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
