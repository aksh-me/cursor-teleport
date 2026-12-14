"""Draw every ink frame and write the trimmed PNGs plus manifest.json.

    .venv\\Scripts\\python tools\\generate_frames.py                       all made directions
    .venv\\Scripts\\python tools\\generate_frames.py --edge right --liquid-scale 2 --out build/art/small
"""
import argparse
import json
import shutil
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from pathlib import Path

import cv2
import numpy as np
from inkart import poses, shapes
from PIL import Image

ROOT = Path(__file__).parents[1]
EDGES = ["right", "left", "top", "bottom"]
OPPOSITE = {"right": "left", "left": "right", "top": "bottom", "bottom": "top"}
LIQUID_SCALE = 2.6


def trim(image):
    """Cut away empty borders. Returns (image, [left, top]), or None if it's all empty."""
    ys, xs = np.nonzero(image[..., 3])
    if not len(ys):
        return None
    top, left = int(ys.min()), int(xs.min())
    return image[top : ys.max() + 1, left : xs.max() + 1], [left, top]


def make(job, scale, out):
    """Draw one frame and save its layers. Returns {set name: (index, manifest entry)}."""
    cv2.setNumThreads(1)
    kind, edge, version, index = job
    done = {}
    for layer, image in poses.frame(kind, edge, version, index, scale).items():
        name = f"{kind}/{edge}/{layer}" + (f"/{version}" if kind == "entry" else "")
        cut = trim(image)
        if cut is None:
            done[name] = index, None
            continue
        small, offset = cut
        file = out / name / f"{index:04}.png"
        file.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(small[..., [0, 3]], "LA").save(file)  # grey + alpha, so half the size
        done[name] = index, {"file": file.relative_to(out).as_posix(), "offset": offset,
                             "size": [small.shape[1], small.shape[0]]}
    return done


def generate(edges, scale, out):
    shutil.rmtree(out, ignore_errors=True)
    jobs = []
    for edge in edges:
        jobs += [("exit", edge, "joined", i) for i in range(poses.EXIT_FRAMES)]
        jobs += [("entry", OPPOSITE[edge], "joined", i) for i in range(poses.ENTRY_FRAMES)]
        jobs += [("entry", OPPOSITE[edge], "flying", i) for i in range(4, poses.ENTRY_FRAMES)]
    sets = {}
    with ProcessPoolExecutor() as pool:
        for done in pool.map(make, jobs, repeat(scale), repeat(out)):
            for name, (index, entry) in done.items():
                count = poses.EXIT_FRAMES if name.startswith("exit") else poses.ENTRY_FRAMES
                sets.setdefault(name, [None] * count)[index] = entry
    for name in [n for n in sets if n.endswith("/flying")]:
        sets[name][:4] = sets[name.replace("/flying", "/joined")][:4]
    manifest = {
        "fps": 60, "scale": shapes.SCALE, "canvas": shapes.CANVAS,
        "anchor": [shapes.CANVAS * shapes.SCALE // 2] * 2, "liquid_scale": scale,
        "joined_reach": poses.STREAM_UNITS * scale,
        "attach": {OPPOSITE[e]: [[round(float(v), 2) for v in poses.attach(OPPOSITE[e], i, scale)]
                                 for i in range(poses.ENTRY_FRAMES)] for e in edges},
        "sets": dict(sorted(sets.items())),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--edge", action="append", choices=list(OPPOSITE), help="exit edge; repeat for more")
    parser.add_argument("--liquid-scale", type=float, default=LIQUID_SCALE)
    parser.add_argument("--out", type=Path, default=ROOT / "assets" / "frames")
    options = parser.parse_args()
    started = time.time()
    generate(options.edge or EDGES, options.liquid_scale, options.out.resolve())
    print(f"done in {time.time() - started:.0f} s: {options.out}")
