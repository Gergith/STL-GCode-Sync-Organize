"""The settings file."""
from __future__ import annotations

import json
import os
from pathlib import Path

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
        return parse(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise ConfigError(f"No settings yet. Run: stlsync init   (looked for {path})")
    except ValueError as e:
        raise ConfigError(f"{path} can't be read: {e}")


def parse(raw: dict) -> dict:
    """Check the settings and turn folder names into paths."""
    try:
        cfg = json.loads(json.dumps(raw))
        cfg["library"] = Path(cfg["library"]).expanduser()
        cfg["pickup_folders"] = [Path(p).expanduser() for p in cfg["pickup_folders"]]
        for name, p in cfg["printers"].items():
            if not name or name != name.strip(". ") or any(c in name for c in '/\\:*?"<>|'):
                raise ConfigError(f'"{name}" can\'t be used as a printer name, because it is also a folder name')
            if not isinstance(p["identify"], list) or not all(isinstance(w, str) and w.strip() for w in p["identify"]):
                raise ConfigError(f'"identify" for {name} must be a list of words')
            if p.get("url") and not p["url"].lower().startswith(("http://", "https://")):
                raise ConfigError(f"The OctoPrint address for {name} must start with http://")
    except KeyError as e:
        raise ConfigError(f"The settings are missing {e}")
    except (ValueError, TypeError, AttributeError) as e:
        raise ConfigError(f"The settings can't be read: {e}")
    for folder in cfg["pickup_folders"]:
        a, b = folder.resolve(), cfg["library"].resolve()
        if a == b or b in a.parents:
            raise ConfigError(f"Pickup folder {folder} must not be inside the library")
    return cfg


def save(path: Path, raw: dict) -> None:
    parse(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".new")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # it holds API keys
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(raw, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
