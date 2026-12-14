import pytest
from test_screens import MAIN, SECOND
from test_tray import FakeGuard, app  # noqa: F401

from cursor_teleport import win32
from cursor_teleport.app import Teleporter


@pytest.fixture
def teleporter(app):  # noqa: F811
    t = Teleporter(FakeGuard())
    t.stop()  # tests drive it by hand
    yield t
    t.close()


def test_starts_with_the_real_monitors(teleporter):
    assert teleporter.monitors == win32.list_monitors()


def test_layout_change_shows_cursor_and_rebuilds(teleporter, monkeypatch):
    old = teleporter.windows
    changed = teleporter.monitors[:1]  # as if the others were unplugged
    monkeypatch.setattr(win32, "list_monitors", lambda: changed)
    teleporter.check_layout()
    assert teleporter.monitors == changed
    assert teleporter.windows is not old and list(teleporter.windows) == changed
    assert teleporter.guard.reasons == ["monitors changed"]


def test_nothing_happens_while_the_layout_stays_the_same(teleporter):
    old = teleporter.windows
    teleporter.check_layout()
    assert teleporter.windows is old and teleporter.guard.reasons == []


def test_waits_if_qt_does_not_know_the_new_monitor_yet(teleporter, monkeypatch):
    from cursor_teleport.screens import Monitor, Rect

    before = teleporter.monitors
    new = [*before, Monitor("new", Rect(9000, 9000, 9100, 9100), 1.0)]
    monkeypatch.setattr(win32, "list_monitors", lambda: new)
    teleporter.check_layout()
    assert teleporter.monitors == before  # unchanged, so the next check tries again
    monkeypatch.undo()
    teleporter.check_layout()
    assert teleporter.windows


def test_survives_having_no_monitors(teleporter, monkeypatch):
    monkeypatch.setattr(win32, "list_monitors", lambda: [])
    teleporter.check_layout()
    teleporter.tick()
    assert teleporter.windows == {}
