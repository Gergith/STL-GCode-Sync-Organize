from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import __version__
from .library import Sorter
from .octoprint import Offline, OctoPrint, Refused, Uploader

DEFAULT_CONFIG = Path.home() / ".stlsync" / "config.json"
TEMPLATE = {
    "library": "~/3D Prints",
    "pickup_folders": ["~/Downloads"],
    "check_every_seconds": 30,
    "printers": {
        "Vyper": {"identify": ["anycubic vyper"], "url": "", "api_key": ""},
        "Replicator 2": {"identify": ["replicator 2", "makerbot"], "url": "", "api_key": ""},
    },
}


class ConfigError(Exception):
    pass


def load(path: Path) -> dict:
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
        cfg["library"] = Path(cfg["library"]).expanduser()
        cfg["pickup_folders"] = [Path(p).expanduser() for p in cfg["pickup_folders"]]
        for name, p in cfg["printers"].items():
            if not name or name != name.strip(". ") or any(c in name for c in '/\\:*?"<>|'):
                raise ConfigError(f'"{name}" can\'t be used as a printer name, because it is also a folder name')
            if not isinstance(p["identify"], list) or not all(isinstance(w, str) and w.strip() for w in p["identify"]):
                raise ConfigError(f'"identify" for {name} must be a list of words')
    except FileNotFoundError:
        raise ConfigError(f"No settings yet. Run: stlsync init   (looked for {path})")
    except KeyError as e:
        raise ConfigError(f"{path} is missing {e}")
    except (ValueError, TypeError, AttributeError) as e:
        raise ConfigError(f"{path} can't be read: {e}")
    for folder in cfg["pickup_folders"]:
        a, b = folder.resolve(), cfg["library"].resolve()
        if a == b or b in a.parents:
            raise ConfigError(f"Pickup folder {folder} must not be inside the library")
    return cfg


def init(path: Path) -> int:
    if path.exists():
        print(f"Settings already exist: {path}")
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # it will hold API keys
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(TEMPLATE, f, indent=2)
    print(f"Created {path}\nAdd each OctoPrint's address and API key, then run: stlsync check")
    return 0


def check(cfg) -> int:
    ok = True
    for folder in [cfg["library"], *cfg["pickup_folders"]]:
        exists = folder.is_dir()
        ok &= exists
        print(f"{'ok     ' if exists else 'MISSING'} {folder}")
    for name, p in cfg["printers"].items():
        if not (p.get("url") and p.get("api_key")):
            print(f"-       {name}: OctoPrint not set up yet")
            continue
        try:
            octo = OctoPrint(p["url"], p["api_key"])
            version = octo.version()
            octo.root_files()
            print(f"ok      {name}: OctoPrint {version}")
        except (Offline, Refused) as e:
            ok = False
            print(f"PROBLEM {name}: {e}")
    return 0 if ok else 1


def one_pass(cfg, dry_run=False, log=print):
    sorter = Sorter(cfg["library"], cfg["printers"], dry_run, log)
    for folder in [sorter.inbox, *cfg["pickup_folders"]]:
        if folder.is_dir():
            sorter.sort_folder(folder)
    status = {} if dry_run else Uploader(cfg["library"], cfg["printers"], log).run()
    return sorter.waiting, status


def report(waiting, status, log=print):
    for name, reason in waiting.items():
        log(f"Inbox: {name}: {reason}")
    for printer, text in status.items():
        log(f"{printer}: {text}")


def watch(cfg) -> int:
    def log(text):
        print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True)

    log("Watching. Press Ctrl+C to stop.")
    last = None
    try:
        while True:
            try:
                result = one_pass(cfg, log=log)
                if result != last:
                    report(*result, log=log)
                    last = result
            except OSError as e:  # e.g. a file moved by the sync tool mid-pass: try again next time
                log(f"Will try again: {e}")
            time.sleep(max(5, cfg.get("check_every_seconds", 30)))
    except KeyboardInterrupt:
        return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="stlsync", description="Organize, pair and sync STL and G-code files.")
    ap.add_argument("--version", action="version", version=__version__)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="settings file to use")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create the settings file")
    sub.add_parser("check", help="check the folders and OctoPrint connections")
    run = sub.add_parser("run", help="sort and upload once")
    run.add_argument("--dry-run", action="store_true", help="only show what would move")
    sub.add_parser("watch", help="keep sorting and uploading until stopped")
    imp = sub.add_parser("import", help="copy an existing folder of files into the library")
    imp.add_argument("folder", type=Path)
    imp.add_argument("--dry-run", action="store_true", help="only show what would be copied")
    args = ap.parse_args(argv)
    try:
        if args.command == "init":
            return init(args.config)
        cfg = load(args.config)
        if args.command == "check":
            return check(cfg)
        if not cfg["library"].is_dir():
            # Don't create it: a missing library may be an unplugged drive or a typo.
            raise ConfigError(f"The library folder doesn't exist: {cfg['library']}")
        if args.command == "watch":
            return watch(cfg)
        if args.command == "import":
            src, lib = args.folder.expanduser().resolve(), cfg["library"].resolve()
            if not src.is_dir() or src == lib or lib in src.parents or src in lib.parents:
                raise ConfigError("Choose an existing folder that is separate from the library")
            sorter = Sorter(cfg["library"], cfg["printers"], args.dry_run)
            sorter.sort_folder(src, copy=True, recursive=True)
            report(sorter.waiting, {})
            return 0
        report(*one_pass(cfg, args.dry_run))
        return 0
    except ConfigError as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
