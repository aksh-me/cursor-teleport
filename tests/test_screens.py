import pytest

from cursor_teleport import win32
from cursor_teleport.screens import Monitor, Rect, facing_edges, find_crossing, monitor_at

# The real two-monitor layout this app was first built on.
SECOND = Monitor("second", Rect(-1920, -281, 0, 799), 1.0)
MAIN = Monitor("main", Rect(0, 0, 1920, 1080), 1.25)
TOP = Monitor("top", Rect(0, 0, 1920, 1080), 1.0)
BOTTOM = Monitor("bottom", Rect(0, 1080, 2560, 2520), 1.5)


@pytest.mark.parametrize("src,dst,p0,p1,expected", [
    (SECOND, MAIN, (-100, 200), (100, 300), ("right", (0, 250), "left", (0, 250))),
    (MAIN, SECOND, (100, 300), (-100, 200), ("left", (0, 250), "right", (0, 250))),
    # A jump from the part of SECOND that sits above MAIN: the heights differ.
    (SECOND, MAIN, (-50, -200), (30, 0), ("right", (0, -75), "left", (0, 0))),
    (TOP, BOTTOM, (500, 1000), (700, 1160), ("bottom", (600, 1080), "top", (600, 1080))),
    (BOTTOM, TOP, (700, 1160), (500, 1000), ("top", (600, 1080), "bottom", (600, 1080))),
])
def test_find_crossing(src, dst, p0, p1, expected):
    c = find_crossing(src, dst, p0, p1)
    assert (c.exit_edge, c.exit_point, c.entry_edge, c.entry_point) == expected
    assert (c.src, c.dst) == (src, dst)


def test_left_edge_belongs_to_the_monitor_and_right_edge_does_not():
    assert monitor_at([SECOND, MAIN], 0, 100) is MAIN
    assert monitor_at([SECOND, MAIN], -1, 100) is SECOND
    assert monitor_at([SECOND, MAIN], 1920, 100) is None
    assert monitor_at([SECOND, MAIN], 100, -50) is None


def test_fast_flick_across_a_middle_monitor():
    a = Monitor("a", Rect(0, 0, 100, 100), 1.0)
    c = Monitor("c", Rect(200, 0, 300, 100), 1.0)
    crossing = find_crossing(a, c, (50, 0), (250, 80))
    assert crossing.exit_point == (100, 20)
    assert crossing.entry_point == (200, 60)


@pytest.mark.parametrize("p0,p1,exit_edge,entry_edge", [
    ((90, 50), (110, 120), "right", "left"),
    ((50, 90), (120, 110), "bottom", "top"),
])
def test_diagonal_neighbours_use_the_side_the_path_leaves_through(p0, p1, exit_edge, entry_edge):
    a = Monitor("a", Rect(0, 0, 100, 100), 1.0)
    b = Monitor("b", Rect(100, 100, 200, 200), 1.0)
    c = find_crossing(a, b, p0, p1)
    assert (c.exit_edge, c.entry_edge) == (exit_edge, entry_edge)


def test_facing_edges_for_one_monitor_is_empty():
    assert facing_edges([MAIN]) == set()


def test_facing_edges_for_a_side_by_side_layout():
    assert facing_edges([SECOND, MAIN]) == {
        (SECOND, "right", MAIN, "left"),
        (MAIN, "left", SECOND, "right"),
    }


def test_list_monitors_matches_the_cursor():
    monitors = win32.list_monitors()
    assert monitor_at(monitors, *win32.cursor_pos()) in monitors
    assert all(m.scale >= 1 and m.rect.right > m.rect.left for m in monitors)
