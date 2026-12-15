import pytest
from test_screens import MAIN, SECOND
from test_tray import FakeGuard, app  # noqa: F401

from cursor_teleport import win32
from cursor_teleport.app import Teleporter
from cursor_teleport.config import Config
from cursor_teleport.screens import facing_edges

pytestmark = pytest.mark.desktop  # places real windows on the real monitors


@pytest.fixture
def teleporter(app):  # noqa: F811
    t = Teleporter(FakeGuard(), Config())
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


def test_layout_change_mid_effect_stops_it(teleporter, monkeypatch):
    teleporter.test_effect()
    assert teleporter.player.playing
    monkeypatch.setattr(win32, "list_monitors", lambda: teleporter.monitors[:1])
    teleporter.check_layout()
    assert not teleporter.player.playing
    assert "monitors changed" in teleporter.guard.reasons


@pytest.fixture
def cross(teleporter, monkeypatch):
    """Jump from one real monitor to the next. Nothing else on the PC can interfere."""
    if len(teleporter.monitors) < 2:
        pytest.skip("needs two monitors")
    monkeypatch.setattr(win32, "mouse_button_down", lambda: False)
    monkeypatch.setattr(win32, "fullscreen_rects", lambda: [])
    a, b = next((a, b) for a, _, b, _ in facing_edges(teleporter.monitors))

    def go(back=False):
        for m in (b, a) if back else (a, b):
            spot = (m.rect.left + m.rect.right) // 2, (m.rect.top + m.rect.bottom) // 2
            monkeypatch.setattr(win32, "cursor_pos", lambda spot=spot: spot)
            teleporter.tick()

    return go


def test_crossing_starts_the_effect(teleporter, cross):
    cross()
    assert teleporter.player.playing


def test_lock_screen_stops_the_effect_quietly(teleporter, cross, monkeypatch, caplog):
    """GetCursorPos fails on the lock screen and UAC prompts."""
    cross()

    def locked():
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(win32, "cursor_pos", locked)
    for _ in range(50):
        teleporter.tick()
    assert not teleporter.player.playing
    assert caplog.text.count("cursor position") <= 1


def test_skipped_crossing_plays_nothing_and_is_logged(teleporter, cross, monkeypatch, caplog):
    caplog.set_level("INFO")
    monkeypatch.setattr(win32, "mouse_button_down", lambda: True)
    cross()
    assert not teleporter.player.playing
    assert "skipped: dragging" in caplog.text


def test_crossing_back_within_the_cooldown_stops_the_effect(teleporter, cross):
    """Otherwise the arrow would keep re-forming on a monitor the cursor already left."""
    cross()
    cross(back=True)
    assert not teleporter.player.playing
    assert teleporter.guard.reasons == ["crossed again"]


def test_turning_it_off_stops_a_running_effect(teleporter, cross):
    cross()
    teleporter.cfg.enabled = False
    teleporter.apply()
    assert not teleporter.player.playing


def test_settings_reach_the_player(teleporter):
    teleporter.cfg.slow_mo, teleporter.cfg.speed_lines = True, False
    teleporter.cfg.effect_scale = 0.75
    normal = teleporter.player.store.canvas
    teleporter.apply()
    assert teleporter.player.slow == 4 and not teleporter.player.speed_lines
    assert teleporter.player.store.canvas == 0.75 * normal


def test_test_effect_starts_on_the_monitor_with_the_cursor(teleporter, monkeypatch):
    if len(teleporter.monitors) < 2:
        pytest.skip("needs two monitors")
    for m in teleporter.monitors:
        monkeypatch.setattr(win32, "cursor_pos", lambda r=m.rect: (r.left + 50, r.top + 50))
        teleporter.test_effect()
        assert teleporter.player._crossing.src == m


def test_effect_from_the_menu_needs_two_monitors(teleporter, monkeypatch):
    only = teleporter.monitors[:1]
    monkeypatch.setattr(win32, "list_monitors", lambda: only)
    teleporter.check_layout()
    teleporter.test_effect()
    assert not teleporter.player.playing


def test_cursor_ratio_is_the_users_cursor_size():
    assert 0.5 <= win32.cursor_ratio() <= 8


def test_waits_if_qt_is_behind_at_startup(app, monkeypatch):  # noqa: F811
    from cursor_teleport.screens import Monitor, Rect

    monkeypatch.setattr(win32, "list_monitors", lambda: [Monitor("x", Rect(9000, 9000, 9100, 9100), 1.0)])
    t = Teleporter(FakeGuard(), Config())
    t.stop()
    t.tick()
    t.apply()
    t.close()


def test_survives_having_no_monitors(teleporter, monkeypatch):
    monkeypatch.setattr(win32, "list_monitors", lambda: [])
    teleporter.check_layout()
    teleporter.tick()
    assert teleporter.windows == {}
