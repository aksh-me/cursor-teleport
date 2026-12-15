import pytest
from test_screens import BOTTOM, MAIN, SECOND, TOP

from cursor_teleport.player import Player, Windows
from cursor_teleport.screens import find_crossing
from cursor_teleport.tracker import Event

ENTRY = (0, 250)  # on MAIN, from the crossing below


class FakeGuard:
    def __init__(self):
        self.log, self.hidden, self.allow = [], False, True

    def hide(self, limit_ms):
        self.log.append(("hide", limit_ms))
        self.hidden = self.allow
        return self.allow

    def show(self, reason):
        self.log.append(("show", reason))
        self.hidden = False


class FakeWindow:
    def __init__(self, monitor):
        self.monitor, self.visible, self.layers, self.anchor, self.opacity = monitor, False, [], None, 1
        self.broken = False

    def place(self, anchor, canvas):
        self.anchor = anchor

    def draw(self, layers, opacity=1.0):
        if self.broken:
            raise RuntimeError("no more graphics memory")
        self.visible, self.layers, self.opacity = True, layers, opacity

    def hide(self):
        self.visible = False


class FakeStore:
    """Every sprite is just its own description."""

    joined_reach, canvas, arrow_canvas = 78, 448, 160

    def get(self, *key):
        return key

    def attach(self, edge, index):
        return (0, 10)

    def logical(self, monitor):
        return monitor.scale


class Stage:
    def __init__(self, src, dst, p0, p1):
        self.now = 1000.0
        self.guard = FakeGuard()
        self.windows = {m: Windows(FakeWindow(m), FakeWindow(m)) for m in (src, dst)}
        self.player = Player(self.guard, FakeStore(), self.windows, clock=lambda: self.now)
        self.event = Event(find_crossing(src, dst, p0, p1), 1500)
        self.src, self.dst = self.windows[src], self.windows[dst]

    def at(self, ms, live=(60, 260), button=False):
        self.now = 1000 + ms
        self.player.tick(live, button)

    def shown(self, window):
        return [layer[0][2] for layer in window.layers] if window.visible else []

    def all_hidden(self):
        return not any(w.visible for pair in self.windows.values() for w in pair)


@pytest.fixture
def stage():
    return Stage(SECOND, MAIN, (-100, 200), (100, 300))


def test_hides_at_start_and_shows_at_300_ms(stage):
    stage.player.start(stage.event)
    assert stage.guard.log == [("hide", 675)]
    stage.at(299)
    assert stage.guard.hidden
    stage.at(300)
    assert not stage.guard.hidden
    assert len(stage.guard.log) == 2


def test_effect_arrow_stays_one_tick_after_the_real_one_returns(stage):
    stage.player.start(stage.event)
    stage.at(290)
    stage.at(301)
    assert stage.dst.arrow.visible  # both at the same spot, so there's no blink
    stage.at(309)
    assert not stage.dst.arrow.visible
    assert stage.dst.edge.visible  # the last droplets are still fading


def test_everything_is_gone_at_450_ms(stage):
    stage.player.start(stage.event)
    stage.at(440)
    assert stage.player.playing
    stage.at(450)
    assert not stage.player.playing and stage.all_hidden() and not stage.guard.hidden


def test_exit_plays_on_the_old_monitor_then_entry_on_the_new_one(stage):
    stage.player.start(stage.event)
    stage.at(10)
    assert stage.shown(stage.src.edge) == ["splash", "cursor"]
    assert stage.src.edge.anchor == (0, 250) and not stage.dst.edge.visible
    stage.at(70)
    assert stage.shown(stage.dst.edge)[:2] == ["speedlines", "splash"]
    stage.at(301)
    assert not stage.src.edge.visible


def test_arrow_ends_exactly_on_the_live_cursor(stage):
    stage.player.start(stage.event)
    stage.at(120, live=(40, 255))
    stage.at(299.999, live=(333, 444))
    assert stage.dst.arrow.anchor == (333, 444)


@pytest.mark.parametrize("live,stream", [((60, 260), True), ((600, 300), False)])
def test_joined_when_near_and_flying_when_far(stage, live, stream):
    stage.player.start(stage.event)
    for ms in (70, 120, 200):
        stage.at(ms, live)
    assert ("stream" in stage.shown(stage.dst.edge)) is stream
    assert stage.dst.arrow.layers[0][0][3] == ("joined" if stream else "flying")


def test_choice_between_joined_and_flying_never_flips(stage):
    stage.player.start(stage.event)
    stage.at(120, (60, 260))
    stage.at(250, (900, 260))
    assert stage.dst.arrow.layers[0][0][3] == "joined"


def test_click_shows_cursor_at_once_and_fades_the_arrow(stage):
    stage.player.start(stage.event)
    stage.at(150)
    stage.at(158, button=True)
    assert not stage.guard.hidden
    stage.at(200)
    assert 0 < stage.dst.arrow.opacity < 1
    stage.at(260)
    assert not stage.dst.arrow.visible
    stage.at(310)
    assert len(stage.guard.log) == 2  # not shown a second time


def test_recross_cancels_then_starts_fresh(stage):
    stage.player.start(stage.event)
    stage.at(150)
    stage.now = 1200
    stage.player.start(stage.event)
    assert [entry[0] for entry in stage.guard.log] == ["hide", "show", "hide"]
    assert stage.player.playing and not stage.dst.edge.visible


def test_cancel_shows_cursor_and_hides_everything(stage):
    stage.player.start(stage.event)
    stage.at(150)
    stage.player.cancel("monitors changed")
    assert stage.guard.log[-1] == ("show", "monitors changed")
    assert stage.all_hidden() and not stage.player.playing


def test_error_while_drawing_shows_cursor(stage):
    stage.player.start(stage.event)
    stage.dst.edge.broken = True
    with pytest.raises(RuntimeError):
        stage.at(70)
    assert not stage.guard.hidden and not stage.player.playing


def test_no_effect_if_guard_refuses_to_hide(stage):
    stage.guard.allow = False
    stage.player.start(stage.event)
    stage.at(10)
    assert stage.all_hidden() and not stage.player.playing


def test_slow_mo_stretches_everything(stage):
    stage.player.slow = 4
    stage.player.start(stage.event)
    assert stage.guard.log == [("hide", 2700)]
    stage.at(1199)
    assert stage.guard.hidden
    stage.at(1201)
    assert not stage.guard.hidden


def test_speed_lines_can_be_turned_off(stage):
    stage.player.speed_lines = False
    stage.player.start(stage.event)
    stage.at(70)
    assert "speedlines" not in stage.shown(stage.dst.edge)


def test_test_mode_keeps_its_own_target(stage):
    stage.player.start(stage.event, target=(110, 250))
    stage.at(299.999, live=(1500, 900))
    assert stage.dst.arrow.anchor == (110, 250)


def test_stacked_monitors_use_top_and_bottom():
    s = Stage(TOP, BOTTOM, (500, 1000), (700, 1160))
    s.player.start(s.event)
    s.at(10, live=(650, 1200))
    assert s.src.edge.layers[0][0][:2] == ("exit", "bottom")
    s.at(70, live=(650, 1200))
    assert s.dst.edge.layers[0][0][:2] == ("entry", "top")
