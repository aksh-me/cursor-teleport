import pytest
from test_screens import MAIN, SECOND

from cursor_teleport.tracker import Tracker


@pytest.fixture
def tracker():
    return Tracker([SECOND, MAIN])


def test_no_event_while_on_one_monitor(tracker):
    assert tracker.sample(0, (100, 100)) is None
    assert tracker.sample(8, (500, 100)) is None


def test_first_sample_never_fires(tracker):
    assert tracker.sample(0, (-5, 100)) is None


def test_event_on_crossing_has_the_right_edges(tracker):
    tracker.sample(0, (-100, 200))
    event = tracker.sample(8, (100, 300))
    assert (event.crossing.exit_edge, event.crossing.entry_edge) == ("right", "left")
    assert event.crossing.exit_point == (0, 250)
    assert tracker.sample(16, (200, 300)) is None


def test_speed_is_logical_px_per_second_over_50_ms(tracker):
    tracker.sample(0, (1900, 100))  # far away, but too long ago to count
    tracker.sample(1000, (99, 100))
    event = tracker.sample(1050, (-1, 100))  # 100 real px in 50 ms at 125%
    assert event.speed == pytest.approx(1600)


def test_speed_follows_the_path_not_the_shortcut(tracker):
    tracker.sample(0, (-40, 100))
    tracker.sample(25, (-80, 100))
    event = tracker.sample(50, (0, 100))
    assert event.speed == pytest.approx(120 / 0.05)


def test_speed_uses_the_last_step_when_samples_are_late(tracker):
    tracker.sample(0, (-100, 100))
    event = tracker.sample(200, (100, 100))
    assert event.speed == pytest.approx(1000)


def test_position_off_every_monitor_is_ignored(tracker):
    tracker.sample(0, (-100, 100))
    assert tracker.sample(8, (100, -5000)) is None
    assert tracker.sample(16, (100, 100)).crossing.exit_edge == "right"


def test_reset_forgets_the_old_layout(tracker):
    tracker.sample(0, (-100, 100))
    tracker.reset([MAIN])
    assert tracker.sample(8, (100, 100)) is None
