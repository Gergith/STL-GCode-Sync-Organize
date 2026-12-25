"""Moves files into the library. Nothing is ever deleted or overwritten."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import time
from pathlib import Path

from .rules import GCODE_TYPES, MODEL_TYPES, GcodeInfo, detect_printer, key, model_names, stl_height

SETTLE_SECONDS = 10  # leave files alone that may still be downloading or exporting


def digest(path: Path) -> str:
    h = hashlib.sha1()  # the same hash OctoPrint reports for its files
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


_seen: dict = {}


def cached_digest(path: Path) -> str:
    """Like digest, but only reads a file again if its size or date changed."""
    st = path.stat()
    stamp = (st.st_size, st.st_mtime_ns)
    if _seen.get(path, (None,))[0] != stamp:
        _seen[path] = (stamp, digest(path))
    return _seen[path][1]


def usable(path: Path, types: set) -> bool:
    n = path.name
    return (
        path.suffix.lower() in types
        and not n.startswith((".", "~"))
        and ".sync-conflict-" not in n
        and path.is_file()
        and not path.is_symlink()
    )


def free_path(path: Path, taken=()) -> Path:
    n, candidate = 2, path
    while candidate.exists() or candidate in taken:
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return candidate


def transfer(src: Path, dst: Path, copy: bool) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not copy and src.stat().st_dev == dst.parent.stat().st_dev:
        os.rename(src, dst)
        return
    # Copy under a hidden name first, so a sync tool never picks up half a file.
    tmp = dst.with_name(f".stlsync-{os.getpid()}-{dst.name}.tmp")
    try:
        shutil.copy2(src, tmp)
        if digest(tmp) != digest(src):
            raise OSError(f"{src.name} changed while it was being copied")
        os.rename(tmp, dst)
    finally:
        if tmp.exists():
            tmp.unlink()
    if not copy:
        src.unlink()


class Sorter:
    def __init__(self, library: Path, printers: dict, dry_run=False, log=print):
        self.library, self.printers = library, printers
        self.dry_run, self.log = dry_run, log
        self.models_dir = library / "Models"
        self.inbox = library / "Inbox"
        self.duplicates = self.inbox / "Duplicates"
        # Each entry is (where it is filed, where its contents are now). They differ in a dry run.
        self.models = self._scan(MODEL_TYPES)
        self.gcode = self._scan(GCODE_TYPES)
        self.waiting: dict[str, str] = {}

    def _scan(self, types):
        if not self.models_dir.is_dir():
            return []
        return [(p, p) for p in sorted(self.models_dir.rglob("*")) if usable(p, types)]

    def sort_folder(self, folder: Path, copy=False, recursive=False) -> None:
        """File everything in a folder: models first, so their G-code can find them."""
        found = sorted(folder.rglob("*") if recursive else folder.iterdir())
        now = time.time()
        for types, place in ((MODEL_TYPES, self._place_model), (GCODE_TYPES, self._place_gcode)):
            for path in found:
                try:
                    if not usable(path, types) or self.duplicates in path.parents:
                        continue
                    if not copy and now - path.stat().st_mtime < SETTLE_SECONDS:
                        continue
                    if path.stat().st_size:
                        place(path, copy)
                except OSError as e:
                    self.log(f"Skipped {path.name}: {e}")

    def _same(self, path, entries) -> bool:
        size = path.stat().st_size
        same_size = [now for _, now in entries if now != path and now.stat().st_size == size]
        return bool(same_size) and cached_digest(path) in {cached_digest(p) for p in same_size}

    def _file(self, path, dst, copy, entries=None):
        dst = free_path(dst, {d for d, _ in (entries or [])})
        self.log(f"{path.name} -> {dst.relative_to(self.library)}")
        if not self.dry_run:
            transfer(path, dst, copy)
        if entries is not None:
            entries.append((dst, path if self.dry_run else dst))

    def _to_inbox(self, path, reason, copy):
        self.waiting[path.name] = reason
        if self.inbox in path.parents:
            return
        if self.inbox.is_dir() and self._same(path, [(p, p) for p in self.inbox.iterdir() if p.is_file()]):
            if not copy:
                self._file(path, self.duplicates / path.name, copy)
            return
        self._file(path, self.inbox / path.name, copy)

    def _duplicate(self, path, copy):
        if copy:
            self.log(f"{path.name} is already in the library")
        else:
            self._file(path, self.duplicates / path.name, copy)

    def _place_model(self, path, copy):
        if self._same(path, self.models):
            return self._duplicate(path, copy)
        twin = [p for p, _ in self.models if key(p.stem) == key(path.stem) and p.suffix.lower() == path.suffix.lower()]
        if twin:
            where = twin[0].parent.relative_to(self.library)
            return self._to_inbox(path, f"a different model with this name is already in {where}", copy)
        # A .3mf project goes next to the .stl of the same name.
        sibling = [p for p, _ in self.models if key(p.stem) == key(path.stem)]
        # Windows doesn't allow folder names that end in a dot or space.
        folder = sibling[0].parent if sibling else self.models_dir / (path.stem.rstrip(". ") or "Model")
        self._file(path, folder / path.name, copy, self.models)

    def _place_gcode(self, path, copy):
        if self._same(path, self.gcode):
            return self._duplicate(path, copy)
        info = GcodeInfo(path)
        printer = detect_printer(info, self.printers)
        if not printer:
            return self._to_inbox(path, "can't tell which printer it is for", copy)
        folders = self._matches(path, info)
        if len(folders) == 1:
            return self._file(path, folders[0] / printer / path.name, copy, self.gcode)
        if folders:
            return self._to_inbox(path, f"{printer} G-code, but {len(folders)} models have this name", copy)
        reason = f"{printer} G-code, but no model has this name"
        inner = {key(re.sub(r"\.\w+$", "", o)) for o in info.objects}
        hint = [p for p, _ in self.models if key(p.stem) in inner]
        if hint:
            reason += f" (maybe {hint[0].parent.relative_to(self.library)}?)"
        self._to_inbox(path, reason, copy)

    def _matches(self, path, info) -> list:
        for name in model_names(path.stem):
            hits = [(p, now) for p, now in self.models if key(p.stem) == name]
            folders = list(dict.fromkeys(p.parent for p, _ in hits))
            if len(folders) > 1 and info.height:
                close = [p.parent for p, now in hits if abs((stl_height(now) or -1e9) - info.height) < 0.5]
                if len(set(close)) == 1:
                    return close[:1]
            if folders:
                return folders
        return []

    def assign(self, path: Path, folder: Path | None, printer: str | None) -> Path:
        """File an Inbox file where a person said it goes. No folder means a new model."""
        if path.suffix.lower() in GCODE_TYPES:
            if folder is None or printer not in self.printers:
                raise ValueError("Choose a model and a printer")
            clear = detect_printer(GcodeInfo(path), self.printers)
            if clear and clear != printer:
                raise ValueError(f"This G-code was sliced for the {clear}")
            target = folder / printer / path.name
        elif folder is None:
            # Number the file too, so its G-code can be told apart from the other model's.
            new = free_path(self.models_dir / (path.stem.rstrip(". ") or "Model"))
            target = new / (new.name + path.suffix)
        else:
            target = folder / path.name
        target = free_path(target)
        self.log(f"{path.name} -> {target.relative_to(self.library)}")
        transfer(path, target, copy=False)
        return target
