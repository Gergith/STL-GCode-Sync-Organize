"""What a file is, which printer it is for, and which model it belongs to."""
from __future__ import annotations

import re
import struct
import unicodedata
from pathlib import Path

MODEL_TYPES = {".stl", ".3mf", ".obj", ".step", ".stp"}
GCODE_TYPES = {".gcode", ".gco"}

# Slicers write their notes at the start and end of the file, so only those are read.
_CHUNK = 256 * 1024
_SETTING = re.compile(r"^;\s*([A-Za-z_][\w \[\]]*?)\s*[=:]\s*(.*?)\s*$")
_OBJECT = re.compile(r"^; printing object (.+?) id:\d+", re.M)
# OrcaSlicer's default ending: _{filament type}_{print time}
_ORCA_ENDING = re.compile(r"_[A-Za-z][A-Za-z0-9+\-]*_(?=\d)(?:\d+d)?(?:\d+h)?(?:\d+m)?(?:\d+s)?$")
_PLATE = re.compile(r"_plate_\d+$", re.I)


class GcodeInfo:
    def __init__(self, path: Path):
        with open(path, "rb") as f:
            head = f.read(_CHUNK)
            size = f.seek(0, 2)
            f.seek(max(len(head), size - _CHUNK))
            tail = f.read()
        text = head.decode("utf-8", "replace") + "\n" + tail.decode("utf-8", "replace")
        self.comments = [line.strip() for line in text.splitlines() if line.lstrip().startswith(";")]
        self.settings: dict[str, str] = {}
        for line in self.comments:
            m = _SETTING.match(line)
            if m:
                self.settings.setdefault(m.group(1).lower(), m.group(2))
        self.objects = sorted(set(_OBJECT.findall(text)))

    @property
    def height(self) -> float | None:
        try:
            return float(self.settings["max_z_height"])
        except (KeyError, ValueError):
            return None


def detect_printer(info: GcodeInfo, printers: dict) -> str | None:
    """Name of the one printer this G-code is clearly for, or None if unsure."""
    model = info.settings.get("printer_model")
    if model:
        # The slicer names the printer outright, so nothing else gets a say.
        lines = [model]
    else:
        # Skip lines that name a model file: "makerbot_gnome.stl" says nothing about the printer.
        lines = [c for c in info.comments if not re.search(r"\.(stl|3mf|obj|step|stp)\b", c, re.I)]
    text = "\n".join(lines).lower()
    found = [name for name, p in printers.items() if any(w.lower() in text for w in p["identify"])]
    return found[0] if len(found) == 1 else None


def key(name: str) -> str:
    """Compare names without caring about case, spaces, dashes or how accents are stored."""
    name = unicodedata.normalize("NFC", name).casefold()
    return re.sub(r"[\s_\-]+", " ", name).strip()


def model_names(gcode_stem: str) -> list[str]:
    """Model names this G-code could have been sliced from, most exact first."""
    names = [gcode_stem, _ORCA_ENDING.sub("", gcode_stem)]
    names.append(_PLATE.sub("", names[-1]))
    return list(dict.fromkeys(key(n) for n in names))


def stl_height(path: Path) -> float | None:
    """Height of an STL in its own units, or None if it can't be read."""
    if path.suffix.lower() != ".stl":
        return None
    data = path.read_bytes()
    zs: list[float] = []
    if len(data) >= 84 and len(data) == 84 + 50 * struct.unpack_from("<I", data, 80)[0]:
        for tri in struct.iter_unpack("<12fH", data[84:]):
            zs += (tri[5], tri[8], tri[11])
    else:
        for m in re.finditer(rb"vertex\s+\S+\s+\S+\s+(\S+)", data):
            try:
                zs.append(float(m.group(1)))
            except ValueError:
                return None
    return max(zs) - min(zs) if zs else None
