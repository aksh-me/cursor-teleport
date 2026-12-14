import pytest
from test_screens import BOTTOM, MAIN, SECOND, TOP
from test_tray import app  # noqa: F401

from cursor_teleport.frames import FRAMES_DIR, FrameStore


@pytest.fixture(scope="module")
def store(app):  # noqa: F811
    return FrameStore(FRAMES_DIR, [SECOND, MAIN], 1.0)


def test_loads_only_the_directions_the_layout_needs(store):
    assert {(m.name, kind, edge) for m, kind, edge in store.loaded} == {
        ("second", "exit", "right"), ("main", "entry", "left"),
        ("main", "exit", "left"), ("second", "entry", "right"),
    }


def test_one_monitor_loads_nothing(app):  # noqa: F811
    assert FrameStore(FRAMES_DIR, [MAIN], 1.0).loaded == set()


def test_stacked_monitors_load_top_and_bottom(app):  # noqa: F811
    edges = {(kind, edge) for _, kind, edge in FrameStore(FRAMES_DIR, [TOP, BOTTOM], 1.0).loaded}
    assert edges == {("exit", "bottom"), ("entry", "top"), ("exit", "top"), ("entry", "bottom")}


@pytest.mark.parametrize("ratio", [1.0, 1.5])
def test_sprites_are_scaled_for_the_monitor_and_cursor_size(app, ratio):  # noqa: F811
    store = FrameStore(FRAMES_DIR, [SECOND, MAIN], ratio)
    # Frame 16 is the clean arrow: 12 x 20 logical px plus about 1 px of halo all round.
    sprite = store.get("entry", "left", "cursor", "joined", 16, MAIN)
    assert sprite.pixmap.width() == pytest.approx(14 * 1.25 * ratio, abs=2)
    assert sprite.pixmap.height() == pytest.approx(22 * 1.25 * ratio, abs=2)
    assert sprite.offset == pytest.approx((-1.25 * ratio, -1.25 * ratio), abs=1.5)


def test_empty_frames_are_none(store):
    assert store.get("entry", "left", "cursor", "joined", 0, MAIN) is None
    assert store.get("entry", "left", "stream", "flying", 8, MAIN) is None


def test_shared_frames_are_loaded_once(store):
    a = store.get("entry", "left", "splash", "joined", 2, MAIN)
    assert a is store.get("entry", "left", "splash", "flying", 2, MAIN)


def test_unknown_direction_is_none_instead_of_a_crash(store):
    assert store.get("exit", "top", "cursor", "joined", 3, MAIN) is None


@pytest.mark.parametrize("scale", [0.75, 1.35])
def test_effect_size_changes_the_ink_but_not_the_arrow(app, store, scale):  # noqa: F811
    other = FrameStore(FRAMES_DIR, [SECOND, MAIN], 1.0, scale)

    def widths(kind, edge, layer, index, monitor):
        return [s.get(kind, edge, layer, "joined", index, monitor).pixmap.width() for s in (store, other)]

    for frame in (("entry", "left", "splash", 2, MAIN), ("entry", "left", "cursor", 7, MAIN),
                  ("exit", "right", "cursor", 8, SECOND)):
        normal, changed = widths(*frame)
        assert changed == pytest.approx(normal * scale, abs=1), frame
    for frame in (("exit", "right", "cursor", 0, SECOND), ("entry", "left", "cursor", 17, MAIN)):
        normal, changed = widths(*frame)
        assert changed == normal, frame
    # The stream still meets the arrow, which is scaled around its tip.
    assert other.attach("left", 7) == pytest.approx([v * scale for v in store.attach("left", 7)])
    assert other.attach("left", 17) == store.attach("left", 17)
    assert other.canvas == scale * store.canvas
    assert other.arrow_canvas >= store.arrow_canvas
