"""The committed frames on disk must match what the generator says it made."""
import json
from pathlib import Path

import numpy as np
from generate_frames import trim
from PIL import Image

FRAMES = Path(__file__).parents[1] / "assets" / "frames"
MANIFEST = json.loads((FRAMES / "manifest.json").read_text()) if (FRAMES / "manifest.json").exists() else None


def test_trim_and_offset_rebuild_the_full_canvas():
    full = np.zeros((896, 896, 4), np.uint8)
    full[100:130, 200:260] = 77
    small, offset = trim(full)
    assert small.shape[:2] == (30, 60) and offset == [200, 100]
    again = np.zeros_like(full)
    again[offset[1] : offset[1] + 30, offset[0] : offset[0] + 60] = small
    assert np.array_equal(again, full)


def test_trim_of_an_empty_frame_is_nothing():
    assert trim(np.zeros((896, 896, 4), np.uint8)) is None


def test_manifest_lists_every_file_and_no_extras():
    listed = {f["file"] for frames in MANIFEST["sets"].values() for f in frames if f}
    on_disk = {p.relative_to(FRAMES).as_posix() for p in FRAMES.rglob("*.png")}
    assert listed == on_disk and listed


def test_frame_counts():
    for name, frames in MANIFEST["sets"].items():
        assert len(frames) == (18 if name.startswith("exit") else 20), name


def test_flying_stores_only_what_differs_from_joined():
    for name, frames in MANIFEST["sets"].items():
        if name.endswith("/flying"):
            shared = MANIFEST["sets"][name.replace("/flying", "/joined")]
            assert frames[:4] == shared[:4]


def test_images_have_the_listed_size():
    for frames in MANIFEST["sets"].values():
        for f in filter(None, frames):
            with Image.open(FRAMES / f["file"]) as image:
                assert list(image.size) == f["size"] and image.mode in ("LA", "RGBA")
