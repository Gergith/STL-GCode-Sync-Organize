"""The app: a small web server that only this computer can reach, and the page it shows."""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import threading
import time
import urllib.request
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .config import TEMPLATE, ConfigError, load, parse, save
from .engine import one_pass
from .library import Sorter, usable
from .octoprint import Offline, OctoPrint, Refused, Uploader
from .rules import GCODE_TYPES, MODEL_TYPES, GcodeInfo, detect_printer

PORT = 8737
PAGE = Path(__file__).with_name("page.html")
_THUMB = re.compile(r"; thumbnail begin (\d+)x\d+ \d+\n(.*?); thumbnail end", re.S)


def quiet(*_):
    pass


class App:
    """Everything the page can see and do. One lock, so nothing moves files at the same time."""

    def __init__(self, config_path: Path):
        self.config_path = config_path
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stopped = False
        self.log: deque = deque(maxlen=200)
        self.problems: dict = {}
        self.online: dict = {}
        self.first_run = not config_path.exists()
        self.raw = json.loads(json.dumps(TEMPLATE)) if self.first_run else None
        if self.raw is None:
            load(config_path)  # stop here with a clear message if the settings are broken
            self.raw = json.loads(config_path.read_text(encoding="utf-8"))
        self.cfg = parse(self.raw)
        self.state: dict = {}
        self.refresh()

    # Background work

    def note(self, text):
        self.log.appendleft({"time": time.strftime("%H:%M:%S"), "text": text})

    def ready(self) -> bool:
        return not self.first_run and self.cfg["library"].is_dir()

    def loop(self):
        while not self.stopped:
            try:
                self.ping()
                if self.raw.get("automatic") and self.ready():
                    self.sort_now()
                else:
                    with self.lock:
                        self.refresh()
            except Exception as e:  # e.g. a file moved by the sync tool: try again next time
                self.note(f"Will try again: {e}")
            self.wake.wait(max(5, self.cfg.get("check_every_seconds", 30)))
            self.wake.clear()

    def ping(self):
        online = {}
        for name, p in list(self.cfg["printers"].items()):
            if not (p.get("url") and p.get("api_key")):
                online[name] = {"state": "none", "text": "Not set up"}
                continue
            try:
                online[name] = {"state": "on", "text": "OctoPrint " + OctoPrint(p["url"], p["api_key"], 4).version()}
            except Offline as e:
                online[name] = {"state": "off", "text": "OctoPrint is off" if "reach" in str(e) else str(e)}
            except Refused as e:
                online[name] = {"state": "bad", "text": str(e)}
        self.online = online

    def sort_now(self):
        with self.lock:
            self.need_library()
            sorter, uploader = one_pass(self.cfg, log=self.note)[2:]
            self.problems = uploader.problems
            self.refresh()

    # What the page shows

    def refresh(self):
        cfg, models, inbox, waiting = self.cfg, [], [], {p: 0 for p in self.cfg["printers"]}
        library = cfg["library"]
        if self.ready():
            sorter = Sorter(library, cfg["printers"], dry_run=True, log=quiet)
            uploader = Uploader(library, cfg["printers"], quiet)
            folders: dict = {}
            for path, _ in sorter.models:
                folders.setdefault(path.parent, {"files": [], "gcode": {}})["files"].append(path)
            for path, _ in sorter.gcode:
                printer = path.parent.name
                if printer in cfg["printers"]:
                    folder = folders.setdefault(path.parent.parent, {"files": [], "gcode": {}})
                    sent = uploader.marker(printer, path).exists()
                    waiting[printer] += not sent
                    folder["gcode"].setdefault(printer, []).append({
                        "name": path.name, "path": self.rel(path), "sent": sent,
                        "problem": None if sent else self.problems.get(path)})
            for folder, item in sorted(folders.items(), key=lambda f: f[0].name.casefold()):
                models.append({"folder": self.rel(folder), "name": folder.name, "gcode": item["gcode"],
                               "files": [{"name": f.name, "path": self.rel(f)} for f in item["files"]]})
            if sorter.inbox.is_dir():
                sorter.sort_folder(sorter.inbox)
                for path in sorted(sorter.inbox.iterdir()):
                    if usable(path, MODEL_TYPES | GCODE_TYPES):
                        gcode = path.suffix.lower() in GCODE_TYPES
                        inbox.append({
                            "name": path.name, "path": self.rel(path), "gcode": gcode,
                            "printer": detect_printer(GcodeInfo(path), cfg["printers"]) if gcode else None,
                            "reason": sorter.waiting.get(path.name, "will be filed on the next sort")})
        self.state = {"models": models, "inbox": inbox, "waiting": waiting}

    def snapshot(self) -> dict:
        problem = None
        if not self.first_run and not self.cfg["library"].is_dir():
            problem = f"The library folder can't be found: {self.cfg['library']}"
        printers = []
        for name, p in self.cfg["printers"].items():
            printers.append({"name": name, "url": p.get("url", ""), "has_key": bool(p.get("api_key")),
                             "identify": p["identify"], "waiting": self.state["waiting"].get(name, 0),
                             **self.online.get(name, {"state": "none", "text": "Checking"})})
        return {**self.state, "version": __version__, "first_run": self.first_run, "problem": problem,
                "automatic": bool(self.raw.get("automatic")), "library": self.raw["library"],
                "pickup_folders": self.raw["pickup_folders"], "printers": printers, "log": list(self.log)}

    # What the page can do

    def rel(self, path: Path) -> str:
        return path.relative_to(self.cfg["library"]).as_posix()

    def need_library(self):
        if not self.ready():
            raise ValueError("Choose a library folder in Settings first")

    def inside(self, rel, *tops) -> Path:
        """A path from the page, as long as it really is in the library."""
        library = self.cfg["library"].resolve()
        path = (library / str(rel)).resolve()
        if not any(library / top in path.parents for top in tops) or not path.exists():
            raise ValueError("That file is no longer there")
        return self.cfg["library"] / path.relative_to(library)

    def preview(self, _):
        with self.lock:
            self.need_library()
            moves = []
            one_pass(self.cfg, dry_run=True, log=moves.append)
        return {"moves": moves}

    def sort(self, _):
        self.sort_now()

    def assign(self, data):
        with self.lock:
            self.need_library()
            path = self.inside(data["path"], "Inbox")
            if not usable(path, MODEL_TYPES | GCODE_TYPES):
                raise ValueError("That file can't be filed")
            folder = self.inside(data["folder"], "Models") if data.get("folder") else None
            Sorter(self.cfg["library"], self.cfg["printers"], log=self.note).assign(path, folder, data.get("printer"))
            self.refresh()
        self.wake.set()

    def resend(self, data):
        with self.lock:
            path = self.inside(data["path"], "Models")
            printer = path.parent.name
            if printer not in self.cfg["printers"] or not usable(path, GCODE_TYPES):
                raise ValueError("That isn't G-code for one of your printers")
            Uploader(self.cfg["library"], self.cfg["printers"], quiet).marker(printer, path).unlink(missing_ok=True)
            self.note(f"{path.name} will be sent to the {printer} again")
            self.refresh()
        self.wake.set()

    def automatic(self, data):
        with self.lock:
            self.need_library()
            self._save({**self.raw, "automatic": bool(data["on"])})
        self.wake.set()

    def settings(self, data):
        with self.lock:
            printers = {}
            for p in data["printers"]:
                old = self.raw["printers"].get(p["name"], {})
                if p["name"] in printers:
                    raise ValueError(f"There are two printers called {p['name']}")
                # The page never sees a saved key, so an empty box means "keep it".
                printers[p["name"]] = {**old, "identify": [w.strip() for w in p["identify"] if w.strip()],
                                       "url": p["url"].strip(), "api_key": p["api_key"].strip() or old.get("api_key", "")}
                if not printers[p["name"]]["identify"]:
                    raise ValueError(f"Add at least one word that identifies the {p['name']}")
            missing = [n for n in self.raw["printers"] if n not in printers]
            if missing:
                raise ValueError(f"{missing[0]} is missing")
            raw = {**self.raw, "library": data["library"].strip(), "printers": printers,
                   "pickup_folders": [f.strip() for f in data["pickup_folders"] if f.strip()]}
            cfg = parse(raw)
            if not raw["library"] or not cfg["library"].is_absolute():
                raise ValueError("Write the whole library folder path, for example ~/3D Prints")
            for folder in cfg["pickup_folders"]:
                if not folder.is_absolute() or not folder.is_dir():
                    raise ValueError(f"This pickup folder doesn't exist: {folder}")
            if not cfg["library"].is_dir():
                if not data.get("create_library"):
                    return {"missing_library": str(cfg["library"])}
                cfg["library"].mkdir(parents=True)
            self._save(raw)
            self.refresh()
        self.wake.set()
        return {"saved": True}

    def _save(self, raw):
        save(self.config_path, raw)
        self.raw, self.cfg, self.first_run = raw, parse(raw), False

    def file(self, rel) -> tuple:
        path = self.inside(rel, "Models", "Inbox")
        if not usable(path, {".stl"}):
            raise ValueError("Only STL files can be shown")
        return "application/octet-stream", path.read_bytes()

    def thumb(self, rel) -> tuple:
        """The picture OrcaSlicer stores in its G-code."""
        path = self.inside(rel, "Models", "Inbox")
        if not usable(path, GCODE_TYPES):
            raise ValueError("Not G-code")
        with open(path, encoding="utf-8", errors="replace") as f:
            found = _THUMB.findall(f.read(512 * 1024))
        if not found:
            raise ValueError("No picture")
        text = max(found, key=lambda t: int(t[0]))[1]
        png = base64.b64decode(re.sub(r"[;\s]", "", text))
        if not png.startswith(b"\x89PNG"):
            raise ValueError("No picture")
        return "image/png", png


class Handler(BaseHTTPRequestHandler):
    server_version = "stlsync"
    ACTIONS = {"preview", "sort", "assign", "resend", "automatic", "settings"}

    def allowed(self) -> bool:
        # Stops other websites from reaching the app through a made-up address.
        port = self.server.server_port
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        app, url = self.server.app, urlsplit(self.path)
        if not self.allowed():
            return self.reply(403, {"error": "Not allowed"})
        rel = parse_qs(url.query).get("path", [""])[0]
        try:
            if url.path == "/":
                page = PAGE.read_text(encoding="utf-8").replace("{{TOKEN}}", self.server.token)
                return self.send(200, "text/html; charset=utf-8", page.encode())
            if url.path == "/api/state":
                return self.reply(200, app.snapshot())
            if url.path == "/api/file":
                return self.send(200, *app.file(rel))
            if url.path == "/api/thumb":
                return self.send(200, *app.thumb(rel))
        except (ValueError, OSError) as e:
            return self.reply(404, {"error": str(e)})
        self.reply(404, {"error": "Not found"})

    def do_POST(self):
        name = self.path[len("/api/"):]
        if not self.allowed() or not secrets.compare_digest(self.headers.get("X-Token", ""), self.server.token):
            return self.reply(403, {"error": "This tab is out of date. Reload the page."})
        if not self.path.startswith("/api/") or name not in self.ACTIONS:
            return self.reply(404, {"error": "Not found"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size > 1 << 20:
                raise ValueError("Too much data")
            data = json.loads(self.rfile.read(size) or b"{}")
            self.reply(200, getattr(self.server.app, name)(data) or {})
        except (ConfigError, ValueError, OSError) as e:
            self.reply(400, {"error": str(e)})
        except (KeyError, TypeError, AttributeError):
            self.reply(400, {"error": "Something is missing from that request"})

    def reply(self, code, data):
        self.send(code, "application/json", json.dumps(data).encode())

    def send(self, code, kind, body):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'none'; connect-src 'self'; img-src 'self' data:; "
                         "script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Elsewhere this lets the app restart right away. On Windows it would let two copies share the port.
    allow_reuse_address = os.name != "nt"

    def __init__(self, app: App, port: int):
        super().__init__(("127.0.0.1", port), Handler)
        self.app, self.token = app, secrets.token_urlsafe(24)


def _already_running(url) -> bool:
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url + "/api/state", timeout=5) as r:
            return r.headers.get("Server", "").startswith("stlsync")
    except (OSError, ValueError):
        return False


def serve(config_path: Path, port: int = PORT, browser: bool = True) -> int:
    url = f"http://127.0.0.1:{port}"
    try:
        server = Server(App(config_path), port)
    except OSError:
        if not _already_running(url):
            raise ConfigError(f"Port {port} is used by something else. Try: stlsync app --port {port + 1}")
        print(f"Already running: {url}")
        if browser:
            webbrowser.open(url)
        return 0
    threading.Thread(target=server.app.loop, daemon=True).start()
    print(f"Running at {url}\nKeep this window open. Press Ctrl+C to stop.", flush=True)
    if browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.app.stopped = True
    with server.app.lock:  # let a file that is being moved finish
        return 0
