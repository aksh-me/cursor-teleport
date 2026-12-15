"""Loads the ink frames the current monitors need, already at the right size."""
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap

from .config import FRAMES_DIR  # noqa: F401  re-exported for callers
from .overlay import Sprite
from .screens import Monitor, facing_edges
from .timeline import ink_zoom


class FrameStore:
    def __init__(self, folder: Path, monitors: list[Monitor], cursor_ratio: float,
                 effect_scale: float = 1.0):
        """cursor_ratio: the user's cursor size compared with the Windows default."""
        self.effect_scale = effect_scale
        self._folder, self._ratio = folder, cursor_ratio
        info = json.loads((folder / "manifest.json").read_text())
        self._scale, self._anchor, self._attach = info["scale"], info["anchor"], info["attach"]
        self.joined_reach = info["joined_reach"] * effect_scale
        self.canvas = info["canvas"] * effect_scale
        self.arrow_canvas = self._room_for_arrow(info["sets"]) * max(effect_scale, 1)
        self.loaded: set[tuple[Monitor, str, str]] = set()
        self._sprites = {}
        files = {}
        for src, exit_edge, dst, entry_edge in facing_edges(monitors):
            self.loaded |= {(src, "exit", exit_edge), (dst, "entry", entry_edge)}
        for monitor, kind, edge in self.loaded:
            for name, frames in info["sets"].items():
                if not name.startswith(f"{kind}/{edge}/"):
                    continue
                for index, entry in enumerate(frames):
                    if entry is None:
                        continue
                    zoom = ink_zoom(kind, name.split("/")[2], index, effect_scale)
                    key = entry["file"], self.logical(monitor) * zoom / self._scale
                    if key not in files:
                        files[key] = self._load(entry, key[1])
                    self._sprites[name, index, monitor] = files[key]

    def logical(self, monitor: Monitor) -> float:
        """Real pixels per logical pixel of the art on this monitor."""
        return monitor.scale * self._ratio

    def get(self, kind, edge, layer, version, index, monitor) -> Sprite | None:
        name = f"{kind}/{edge}/{layer}" + (f"/{version}" if kind == "entry" else "")
        return self._sprites.get((name, index, monitor))

    def attach(self, edge: str, index: int) -> tuple[float, float]:
        """Where the stream meets the arrow, in logical px from the arrow's tip."""
        zoom = ink_zoom("entry", "cursor", index, self.effect_scale)
        return tuple(v * zoom for v in self._attach[edge][index])

    def _load(self, entry, factor) -> Sprite:
        image = QImage(str(self._folder / entry["file"]))
        image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        width, height = (max(1, round(v * factor)) for v in entry["size"])
        smooth = Qt.TransformationMode.SmoothTransformation
        image = image.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio, smooth)
        offset = tuple((o - a) * factor for o, a in zip(entry["offset"], self._anchor))
        return Sprite(QPixmap.fromImage(image), offset)

    def _room_for_arrow(self, sets) -> int:
        """The smallest canvas, in logical px, that every arrow frame fits in."""
        furthest = 0
        for name, frames in sets.items():
            if name.startswith("entry/") and "/cursor/" in name:
                for f in filter(None, frames):
                    for start, size, anchor in zip(f["offset"], f["size"], self._anchor):
                        furthest = max(furthest, anchor - start, start + size - anchor)
        return 2 * furthest // self._scale + 4
