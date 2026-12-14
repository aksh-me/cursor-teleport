"""Checks a person can't easily see, run on the frames that ship. Looks are judged by eye."""
from functools import lru_cache

import numpy as np
import pytest
from generate_frames import EDGES, OPPOSITE
from inkart import poses
from test_manifest import FRAMES, MANIFEST
from PIL import Image

SIZE = 896


@lru_cache(maxsize=None)
def frame(kind, edge, version, index):
    """Read a frame back from disk and undo the trimming."""
    layers = {}
    for name, frames in MANIFEST["sets"].items():
        parts = name.split("/")
        if parts[:2] == [kind, edge] and parts[3:] in ([], [version]):
            full = np.zeros((SIZE, SIZE, 4), np.uint8)
            if entry := frames[index]:
                image = np.asarray(Image.open(FRAMES / entry["file"]).convert("RGBA"))
                (left, top), (height, width) = entry["offset"], image.shape[:2]
                full[top : top + height, left : left + width] = image
            layers[parts[2]] = full
    return layers


def sequence(kind, edge, version="joined"):
    count = {"exit": 18, "entry": 20}[kind]
    start = 4 if version == "flying" else 0
    return [frame(kind, edge, version, i) for i in range(start, count)]


def flat(layers):
    """All layers' alpha together, without speed lines."""
    return np.maximum.reduce([a[..., 3] for name, a in layers.items() if name != "speedlines"])


ALL = [("exit", e, "joined") for e in EDGES] + [
    ("entry", OPPOSITE[e], v) for e in EDGES for v in ("joined", "flying")
]


@pytest.mark.parametrize("kind,edge,index", [("exit", "right", 8), ("entry", "left", 10)])
def test_drawing_again_gives_the_shipped_frame(kind, edge, index):
    again = poses.frame(kind, edge, "joined", index, MANIFEST["liquid_scale"])
    for name, image in frame(kind, edge, "joined", index).items():
        assert np.array_equal(image, again[name])


@pytest.mark.parametrize("kind,edge,version", ALL)
def test_layers_have_the_right_size_and_are_grey_only(kind, edge, version):
    for layers in sequence(kind, edge, version):
        for image in layers.values():
            assert image.shape == (SIZE, SIZE, 4) and image.dtype == np.uint8
            assert np.array_equal(image[..., 0], image[..., 1])
            assert np.array_equal(image[..., 1], image[..., 2])


@pytest.mark.parametrize("kind,edge,version", ALL)
def test_nothing_is_cut_off_at_the_canvas_border(kind, edge, version):
    for layers in sequence(kind, edge, version):
        for image in layers.values():
            a = image[..., 3]
            assert max(a[0].max(), a[-1].max(), a[:, 0].max(), a[:, -1].max()) == 0


@pytest.mark.parametrize("kind,edge,version", ALL)
def test_motion_is_smooth(kind, edge, version):
    masks = [flat(layers) > 128 for layers in sequence(kind, edge, version)]
    for i, (a, b) in enumerate(zip(masks, masks[1:])):
        if min(a.sum(), b.sum()) > 1500:  # while there's still a body to compare
            assert (a & b).sum() / min(a.sum(), b.sum()) >= 0.5, f"jump after frame {i}"


def arrow_box(image):
    """Edges of the solid black and white arrow, in logical px from the canvas centre."""
    ys, xs = np.nonzero(image[..., 3] > 200)
    return [(v - SIZE / 2) / 2 for v in (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)]


@pytest.mark.parametrize("edge", EDGES)
def test_entry_ends_on_the_real_arrow(edge):
    # Frame 16 is the last one before the real cursor takes over. The tip is the anchor.
    image = frame("entry", OPPOSITE[edge], "joined", 16)["cursor"]
    assert arrow_box(image) == pytest.approx([0, 0, 12, 20], abs=1.6)
    assert np.array_equal(image, frame("entry", OPPOSITE[edge], "flying", 16)["cursor"])


@pytest.mark.parametrize("edge,corner", [("right", (-12, 0)), ("left", (0, 0)), ("top", (0, 0)), ("bottom", (0, -20))])
def test_exit_starts_with_the_whole_arrow_inside_the_edge(edge, corner):
    x, y = corner
    box = arrow_box(frame("exit", edge, "joined", 0)["cursor"])
    assert box == pytest.approx([x, y, x + 12, y + 20], abs=1.6)


def test_outline_is_dark_and_has_a_light_halo():
    image = frame("entry", "left", "joined", 16)["cursor"].astype(int)
    row = image[448 + 16]  # 8 logical px below the tip, left side of the arrow
    dark = np.nonzero((row[:, 0] < 60) & (row[:, 3] > 200))[0][0]
    halo = row[dark - 4 : dark]
    assert ((halo[:, 0] > 200) & (halo[:, 3] > 60)).any()


@pytest.mark.parametrize("edge", EDGES)
def test_exit_is_almost_gone_at_the_end(edge):
    body = [(flat(layers) > 128).sum() for layers in sequence("exit", edge)]
    assert body[-1] < 0.08 * max(body)


@pytest.mark.parametrize("edge", EDGES)
def test_ink_is_on_the_visible_side_of_the_edge(edge):
    """Anything past the edge is cut off by the app, so most ink must be on the near side."""
    mask = flat(frame("exit", edge, "joined", 8)) > 128
    near = {"right": mask[:, :448], "left": mask[:, 448:], "bottom": mask[:448], "top": mask[448:]}
    assert near[edge].sum() > 0.6 * mask.sum()


@pytest.mark.parametrize("kind,edge,layer,index", [("entry", "left", "speedlines", 1), ("exit", "right", "splash", 13)])
def test_black_details_also_show_on_a_dark_screen(kind, edge, layer, index):
    image = frame(kind, edge, "joined", index)[layer].astype(float)
    alpha = image[..., 3] / 255
    on_dark = image[..., 0] * alpha + 30 * (1 - alpha)
    assert (on_dark > 120).sum() > 1000
