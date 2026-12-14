import pytest
from test_screens import BOTTOM, MAIN, SECOND

from cursor_teleport import win32
from cursor_teleport.config import Config
from cursor_teleport.screens import Rect, find_crossing
from cursor_teleport.tracker import Event, skip_reason

CROSSING = find_crossing(SECOND, MAIN, (-100, 200), (100, 300))


def reason(speed=1500, since=10_000, button=False, fullscreen=(), **settings):
    return skip_reason(Event(CROSSING, speed), since, 0, Config(**settings), button, list(fullscreen))


def test_normal_crossing_plays():
    assert reason() is None


def test_slow_crossing_is_skipped():
    assert reason(speed=699) == "slow"
    assert reason(speed=700) is None


def test_cooldown():
    assert reason(since=599) == "cooldown"
    assert reason(since=600) is None


def test_mouse_button_down_is_skipped():
    assert reason(button=True) == "dragging"
    assert reason(button=True, skip_while_mouse_button_down=False) is None


def test_fullscreen_on_either_monitor():
    assert reason(fullscreen=[SECOND.rect]) == "fullscreen"
    assert reason(fullscreen=[MAIN.rect]) == "fullscreen"
    assert reason(fullscreen=[BOTTOM.rect]) is None
    assert reason(fullscreen=[MAIN.rect], skip_when_foreground_fullscreen=False) is None


def test_disabled():
    assert reason(enabled=False) == "disabled"


M = Rect(0, 0, 1920, 1080)


@pytest.fixture
def foreground(monkeypatch):
    monkeypatch.setattr(win32, "list_monitors", lambda: [MAIN, SECOND])

    def put(kind, rect, maximised=False):
        monkeypatch.setattr(win32, "_foreground", lambda: (kind, rect, maximised))
        return win32.fullscreen_rects()

    return put


def test_fullscreen_window_is_found(foreground):
    assert foreground("Game", MAIN.rect) == [MAIN.rect]


def test_window_over_both_monitors_counts_for_both(foreground):
    r = MAIN.rect, SECOND.rect
    both = Rect(*(f(x) for f, x in [(min, [a.left for a in r]), (min, [a.top for a in r]),
                                    (max, [a.right for a in r]), (max, [a.bottom for a in r])]))
    assert foreground("Game", both) == [MAIN.rect, SECOND.rect]


def test_ordinary_window_is_not_fullscreen(foreground):
    assert foreground("Notepad", Rect(10, 10, 900, 700)) == []


def test_maximised_window_is_not_fullscreen(foreground):
    """On a monitor without a taskbar, a maximised window covers everything too."""
    r = MAIN.rect
    assert foreground("Notepad", Rect(r.left - 8, r.top - 8, r.right + 8, r.bottom + 8), True) == []


@pytest.mark.parametrize("kind", ["Progman", "WorkerW", "Shell_TrayWnd"])
def test_desktop_window_is_not_fullscreen(foreground, kind):
    assert foreground(kind, MAIN.rect) == []


def test_no_window_in_front(monkeypatch):
    monkeypatch.setattr(win32.user32, "GetForegroundWindow", lambda: None)
    assert win32.fullscreen_rects() == []


def test_reads_a_real_window(monkeypatch):
    taskbar = win32.user32.FindWindowW("Shell_TrayWnd", None)
    if not taskbar:
        pytest.skip("no taskbar here")
    monkeypatch.setattr(win32.user32, "GetForegroundWindow", lambda: taskbar)
    kind, rect, maximised = win32._foreground()
    assert kind == "Shell_TrayWnd" and rect.right > rect.left and not maximised
