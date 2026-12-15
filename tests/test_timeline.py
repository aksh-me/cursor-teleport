import pytest

from cursor_teleport.timeline import arrow_anchor, entry_index, exit_index, stream_stretch


def test_exit_runs_18_frames_over_300_ms():
    assert [exit_index(ms) for ms in (0, 299, 300)] == [0, 17, None]


def test_entry_waits_60_ms():
    assert [entry_index(ms) for ms in (0, 59, 60)] == [None, None, 0]


def test_clean_arrow_is_ready_at_300_ms():
    assert [entry_index(ms) for ms in (299, 300, 449, 450)] == [16, 17, 19, None]


def test_every_frame_is_used_in_order():
    seen = [entry_index(ms / 4) for ms in range(240, 1800)]
    assert sorted(set(seen)) == list(range(20)) and seen == sorted(seen)


def test_arrow_starts_at_edge_and_ends_on_live_cursor():
    assert arrow_anchor(60, (0, 250), (600, 300)) == (0, 250)
    assert arrow_anchor(300, (0, 250), (600, 300)) == (600, 300)
    assert arrow_anchor(450, (0, 250), (600, 300)) == (600, 300)


def test_arrow_moves_fast_then_settles():
    x = [arrow_anchor(ms, (0, 0), (100, 0))[0] for ms in (116, 180, 240, 300)]
    assert x[0] == pytest.approx(0, abs=1)
    assert x[1] - x[0] > x[2] - x[1] > x[3] - x[2] > 0


@pytest.mark.parametrize("edge,end", [
    ("left", (120, 30)), ("right", (-120, 30)), ("top", (30, 120)), ("bottom", (30, -120)),
])
def test_stream_is_stretched_to_reach_the_arrow(edge, end):
    a, b, c, d = stream_stretch(edge, 80, end)
    inward = {"left": (80, 0), "right": (-80, 0), "top": (0, 80), "bottom": (0, -80)}[edge]
    x, y = inward
    assert (a * x + c * y, b * x + d * y) == pytest.approx(end)  # its tip lands on the arrow
    along = (0, 50) if edge in ("left", "right") else (50, 0)
    x, y = along
    assert (a * x + c * y, b * x + d * y) == pytest.approx(along)  # its root stays on the edge
