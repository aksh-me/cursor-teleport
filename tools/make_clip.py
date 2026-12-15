"""Saves docs/images/effect.gif: one left-to-right crossing at half speed, for the README.

    .venv\\Scripts\\python tools\\make_clip.py
"""
from pathlib import Path

import numpy as np
from PIL import Image

from contact_sheet import Frames, panel
from cursor_teleport.timeline import END, entry_index, exit_index

ROOT = Path(__file__).parents[1]
SIZE, STEP_MS, SLOW = 360, 1000 / 60, 2


def view(frames, version, ms):
    """Both monitors side by side, cut where they meet."""
    edge = int(SIZE * 0.82)
    i, j = exit_index(ms), entry_index(ms)
    left = panel(frames, "exit", "right", "joined", i or 0, SIZE, 245, empty=i is None)
    right = panel(frames, "entry", "left", version, j or 0, SIZE, 245, empty=j is None)
    both = np.hstack([left[:, :edge], np.full((SIZE, 6), 90, np.float32), right[:, SIZE - edge:]])
    return Image.fromarray(np.clip(both, 0, 255).astype(np.uint8))


def main() -> None:
    frames = Frames(ROOT / "assets" / "frames")
    shots = []
    for version in ("joined", "flying"):
        shots += [view(frames, version, -1)] * 12
        shots += [view(frames, version, k * STEP_MS) for k in range(int(END / STEP_MS) + 1)]
    out = ROOT / "docs" / "images" / "effect.gif"
    shots[0].save(out, save_all=True, append_images=shots[1:], duration=round(STEP_MS * SLOW), loop=0)
    print(out, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
