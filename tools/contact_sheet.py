"""Lay the key poses out like the storyboard, to judge them side by side.

    .venv\\Scripts\\python tools\\contact_sheet.py --frames assets/frames --out build/sheet.png [--dark] [--all]
"""
import argparse
import json
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from cursor_teleport.timeline import (CURSOR_BACK, ENTRY_START, TAKEOVER, arrow_anchor, stream_stretch)

POSES = {
    "exit": [(1, "edge contact"), (4, "melting"), (8, "mid-dissolve"), (12, "dissolving tail"), (16, "vanished")],
    "entry": [(2, "emergence"), (6, "coalescing flow"), (10, "re-forming"), (14, "solidification"), (18, "materialized")],
}
OPPOSITE = {"right": "left", "left": "right", "top": "bottom", "bottom": "top"}


class Frames:
    """Puts the layers of a frame together the way the app does. Works in output px (2x)."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.info = json.loads((self.folder / "manifest.json").read_text())
        self.read = lru_cache(maxsize=None)(self._read)

    def _read(self, file):
        grey, alpha = np.moveaxis(np.asarray(Image.open(self.folder / file).convert("LA"), np.float32), 2, 0)
        return grey, alpha / 255

    def paste(self, view, name, index, at, stretch=None):
        entry = self.info["sets"][name][index]
        if not entry:
            return
        grey, alpha = self.read(entry["file"])
        left = entry["offset"][0] - self.info["anchor"][0]
        top = entry["offset"][1] - self.info["anchor"][1]
        a, b, c, d = stretch or (1, 0, 0, 1)
        matrix = np.float32([[a, c, at[0] + a * left + c * top], [b, d, at[1] + b * left + d * top]])
        size = view.shape[1], view.shape[0]
        alpha = cv2.warpAffine(alpha, matrix, size)
        grey = cv2.warpAffine(grey, matrix, size, borderMode=cv2.BORDER_REPLICATE)
        view += (grey - view) * alpha

    def draw(self, view, kind, edge, version, index, point, live=None):
        """point: where the cursor crossed. live: where the cursor is now (entry only)."""
        if kind == "exit":
            for layer in ("splash", "cursor"):
                self.paste(view, f"exit/{edge}/{layer}", index, point)
            return
        ms = ENTRY_START + (index + 0.5) * (CURSOR_BACK - ENTRY_START) / TAKEOVER
        tip = arrow_anchor(ms, point, live)
        self.paste(view, f"entry/{edge}/speedlines/{version}", index, point)
        self.paste(view, f"entry/{edge}/splash/{version}", index, point)
        if version == "joined":
            attach = self.info["attach"][edge][index]
            scale = self.info["scale"]
            end = [tip[i] - point[i] + attach[i] * scale for i in (0, 1)]
            stretch = stream_stretch(edge, self.info["joined_reach"] * scale, end)
            self.paste(view, f"entry/{edge}/stream/{version}", index, point, stretch)
        self.paste(view, f"entry/{edge}/cursor/{version}", index, tip)


def panel(frames, kind, edge, version, index, size, background, empty=False):
    view = np.zeros((size, size), np.float32) + background
    third = size * 0.82 if kind == "exit" else size * 0.18  # where the monitor's edge is
    other = {"right": "left", "left": "right", "top": "bottom", "bottom": "top"}
    side = edge if kind == "exit" else other[edge]
    at = {"right": (third, size * 0.46), "left": (size - third, size * 0.46),
          "bottom": (size * 0.46, third), "top": (size * 0.46, size - third)}[side]
    inward = {"left": (1, 0.12), "right": (-1, 0.12), "top": (0.12, 1), "bottom": (0.12, -1)}[edge]
    travel = 170 if version == "joined" else 250
    live = (at[0] + inward[0] * travel, at[1] + inward[1] * travel)
    if not empty:
        frames.draw(view, kind, edge, version, index, at, live)
    # Beyond the edge is the other monitor, where the app never draws.
    outside = np.zeros_like(view, bool)
    x, y = int(at[0]), int(at[1])
    beyond = {"right": np.s_[:, x:], "left": np.s_[:, :x], "bottom": np.s_[y:, :], "top": np.s_[:y, :]}
    outside[beyond[edge]] = True
    view[outside] = 110
    return view


def sheet(frames, exit_edge, background, everything=False, size=400):
    rows = [("exit", exit_edge, "joined"), ("entry", OPPOSITE[exit_edge], "joined"),
            ("entry", OPPOSITE[exit_edge], "flying")]
    font = ImageFont.truetype("segoeui.ttf", 18)
    if everything:
        picks = [[(i, "") for i in range(18 if r[0] == "exit" else 20)] for r in rows]
    else:
        picks = [POSES[r[0]] for r in rows]
    gap, label = 10, 28
    width = max(map(len, picks)) * (size + gap) + gap
    page = Image.new("L", (width, len(rows) * (size + label + gap) + gap), 200)
    pen = ImageDraw.Draw(page)
    for r, (row, pick) in enumerate(zip(rows, picks)):
        y = gap + r * (size + label + gap)
        for c, (index, name) in enumerate(pick):
            x = gap + c * (size + gap)
            view = panel(frames, *row, index, size, background)
            page.paste(Image.fromarray(np.clip(view, 0, 255).astype(np.uint8)), (x, y))
            pen.text((x + 4, y + size + 2), f"{row[0]} {row[2] if r else ''} {index}  {name}", 0, font)
    return page


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--frames", type=Path, default=Path("assets/frames"))
    parser.add_argument("--edge", default="right", choices=list(OPPOSITE))
    parser.add_argument("--out", type=Path, default=Path("build/sheet.png"))
    parser.add_argument("--dark", action="store_true")
    parser.add_argument("--all", action="store_true", help="every frame, not just the key poses")
    options = parser.parse_args()
    options.out.parent.mkdir(parents=True, exist_ok=True)
    result = sheet(Frames(options.frames), options.edge, 30 if options.dark else 245, options.all)
    if options.all:
        result = result.resize((result.width // 2, result.height // 2), Image.LANCZOS)
    result.save(options.out)
    print(options.out, result.size)
