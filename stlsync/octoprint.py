"""Uploads each printer's G-code to its own OctoPrint. Never starts a print, never deletes."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from .library import cached_digest, usable
from .rules import GCODE_TYPES, GcodeInfo, detect_printer


class Offline(Exception):
    pass


class Refused(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # don't hand the API key to another address
        return None


class OctoPrint:
    def __init__(self, url: str, api_key: str, timeout=8):
        self.url, self.api_key, self.timeout = url.rstrip("/"), api_key, timeout
        # OctoPrint is on the home network, so ignore any system proxy.
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect).open

    def _call(self, path, data=None, headers=None, timeout=None):
        req = urllib.request.Request(self.url + path, data=data, headers={"X-Api-Key": self.api_key, **(headers or {})})
        try:
            with self._open(req, timeout=timeout or self.timeout) as r:
                body = r.read()
        except urllib.error.HTTPError as e:
            if e.code in (502, 503, 504):
                raise Offline("it is still starting up") from e
            why = {401: "the API key was not accepted", 403: "the API key was not accepted",
                   409: "that file is being printed right now"}.get(e.code, f"it answered with error {e.code}")
            raise Refused(why) from e
        except OSError as e:  # includes timeouts and URLError
            raise Offline("can't be reached") from e
        try:
            return json.loads(body)
        except ValueError as e:
            raise Refused("the answer didn't come from OctoPrint") from e

    def version(self) -> str:
        return self._call("/api/version").get("server", "unknown")

    def root_files(self) -> dict:
        """Files in the root folder, by name."""
        data = self._call("/api/files/local")
        entries = data.get("files") or data.get("children") or []
        if isinstance(entries, dict):
            entries = list(entries.values())
        files = {}
        for e in entries:
            if e.get("type") != "folder":
                files[e["name"]] = e
                files.setdefault(e.get("display") or e["name"], e)
        return files

    def upload(self, path: Path) -> None:
        name = re.sub(r'[\r\n"\\]', "_", path.name)
        edge = uuid.uuid4().hex
        body = (
            f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode() + path.read_bytes() + f"\r\n--{edge}--\r\n".encode()
        self._call("/api/files/local", body, {"Content-Type": f"multipart/form-data; boundary={edge}"}, timeout=300)


class Uploader:
    """The queue is simply every G-code file without a marker.

    Markers live in the synced library and are named after the file's contents, so both
    computers share them without conflicts, and a file you remove from OctoPrint stays removed.
    """

    def __init__(self, library: Path, printers: dict, log=print):
        self.library, self.printers, self.log = library, printers, log
        self.problems: dict = {}  # path -> why it was not sent
        self.markers = library / ".stlsync" / "uploaded"

    def marker(self, printer, path) -> Path:
        return self.markers / printer / cached_digest(path)

    def pending(self, printer) -> list:
        files = [p for p in sorted((self.library / "Models").rglob("*"))
                 if usable(p, GCODE_TYPES) and p.parent.name == printer]
        return [p for p in files if not self.marker(printer, p).exists()]

    def _done(self, printer, path):
        m = self.marker(printer, path)
        m.parent.mkdir(parents=True, exist_ok=True)
        m.touch()

    def run(self) -> dict:
        """Upload what is waiting. Returns the state of each printer in words."""
        status = {}
        for printer, p in self.printers.items():
            waiting = self.pending(printer)
            if not waiting:
                status[printer] = "up to date"
            elif not (p.get("url") and p.get("api_key")):
                status[printer] = f"{len(waiting)} waiting, OctoPrint not set up"
            else:
                status[printer] = self._run_one(printer, OctoPrint(p["url"], p["api_key"]), waiting)
        return status

    def _run_one(self, printer, octo, waiting) -> str:
        problems = []

        def refuse(path, why):
            self.problems[path] = why
            problems.append(f"{path.name} was not sent: {why}")

        try:
            remote = octo.root_files()
            for path in waiting:
                other = detect_printer(GcodeInfo(path), self.printers)
                if other and other != printer:
                    refuse(path, f"it is for the {other}")
                    continue
                there = remote.get(path.name)
                if there and there.get("size") == path.stat().st_size and there.get("hash") in (None, cached_digest(path)):
                    self._done(printer, path)
                    continue
                if there:
                    refuse(path, "OctoPrint has a different file with that name")
                    continue
                try:
                    octo.upload(path)
                except Refused as e:
                    refuse(path, str(e))
                    continue
                self._done(printer, path)
                remote[path.name] = {"size": path.stat().st_size, "hash": cached_digest(path)}
                self.log(f"{path.name} -> {printer}'s OctoPrint")
        except Offline as e:
            return f"{len(self.pending(printer))} waiting, OctoPrint {e}"
        except Refused as e:
            return f"{len(waiting)} waiting: {e}"
        return "; ".join(problems) or "up to date"
