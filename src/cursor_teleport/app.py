"""Ties it together: polls the cursor, spots crossings and starts the effect."""
import logging
import time

from PySide6.QtCore import QObject, Qt, QTimer

from . import win32
from .config import FRAMES_DIR, Config
from .frames import FrameStore
from .overlay import DebugOverlay, SpriteWindow
from .player import Player, Windows
from .screens import Crossing, facing_edges
from .tracker import Event, Tracker, skip_reason

log = logging.getLogger(__name__)
POLL_MS = 8
LAYOUT_CHECK_MS = 1000


class Teleporter(QObject):
    def __init__(self, guard, cfg: Config):
        super().__init__()
        self.guard, self.cfg = guard, cfg
        self.monitors, self.windows = [], {}
        self.player = Player(guard, FrameStore(FRAMES_DIR, [], 1.0), {})  # until _build succeeds
        self._last_effect = float("-inf")
        self._lost_cursor = False
        self._tracker = Tracker([])
        self._debug = None
        self._build(win32.list_monitors())
        self._poll = QTimer(self, interval=POLL_MS, timerType=Qt.TimerType.PreciseTimer)
        self._poll.timeout.connect(self.tick)
        # Windows has no single message for every layout change, so compare once a second.
        self._layout = QTimer(self, interval=LAYOUT_CHECK_MS)
        self._layout.timeout.connect(self.check_layout)
        self._poll.start()
        self._layout.start()

    def tick(self) -> None:
        try:
            pos = win32.cursor_pos()
        except OSError as e:  # the lock screen, Ctrl+Alt+Del and UAC prompts hide it from us
            if not self._lost_cursor:
                log.info("no cursor position until Windows gives it back: %s", e)
            self._lost_cursor = True
            self.player.cancel("no cursor position")
            return
        self._lost_cursor = False
        now = time.perf_counter() * 1000
        event = self._tracker.sample(now, pos)
        if event:
            c = event.crossing
            log.info("crossing: %s %s -> %s %s, %.0f px/s",
                     c.exit_edge, c.exit_point, c.entry_edge, c.entry_point, event.speed)
            if self._debug:
                self._debug.mark(c)
            skip = skip_reason(event, now, self._last_effect, self.cfg,
                               win32.mouse_button_down(), win32.fullscreen_rects())
            if skip:
                log.info("skipped: %s", skip)
                self.player.cancel("crossed again")  # the cursor left the monitor it was playing on
            else:
                self._last_effect = now
                self.player.start(event)
        if self.player.playing:
            self.player.tick(pos, win32.mouse_button_down())

    def check_layout(self) -> None:
        monitors = win32.list_monitors()
        if monitors != self.monitors:
            self.player.cancel("monitors changed")
            self.guard.show("monitors changed")
            self._build(monitors)

    def test_effect(self) -> None:
        """Play the effect from the tray, leaving the monitor the cursor is on."""
        pos = win32.cursor_pos()
        pairs = sorted(facing_edges(self.monitors), key=lambda p: not p[0].rect.contains(*pos))
        if not pairs:
            log.info("test effect needs two monitors")
            return
        src, exit_edge, dst, entry_edge = pairs[0]
        a, b = src.rect, dst.rect
        if exit_edge in ("left", "right"):
            middle = (max(a.top, b.top) + min(a.bottom, b.bottom)) // 2
            points = (getattr(a, exit_edge), middle), (getattr(b, entry_edge), middle)
        else:
            middle = (max(a.left, b.left) + min(a.right, b.right)) // 2
            points = (middle, getattr(a, exit_edge)), (middle, getattr(b, entry_edge))
        x, y = points[1]
        step = {"left": (1, 0), "right": (-1, 0), "top": (0, 1), "bottom": (0, -1)}[entry_edge]
        target = round(x + step[0] * 110 * dst.scale), round(y + step[1] * 110 * dst.scale)
        self.player.start(Event(Crossing(src, dst, exit_edge, points[0], entry_edge, points[1]), 0), target)

    def apply(self) -> None:
        """Use the current settings. Call it after changing cfg."""
        self.player.cancel("settings changed")
        if self.player.store.effect_scale != self.cfg.effect_scale:
            self._load_player()
        self.player.slow = 4 if self.cfg.slow_mo else 1
        self.player.speed_lines = self.cfg.speed_lines

    def set_debug(self, on: bool) -> None:
        if self._debug:
            self._debug.close()
        self._debug = DebugOverlay(self.monitors) if on else None

    def stop(self) -> None:
        self._poll.stop()
        self._layout.stop()

    def close(self) -> None:
        self.stop()
        self.set_debug(False)
        self.player.cancel("closing")
        self._close_windows()

    def _build(self, monitors) -> None:
        """Make everything that belongs to a monitor. If Qt is behind, leave it for the next check."""
        try:
            windows = {m: Windows(SpriteWindow(m), SpriteWindow(m)) for m in monitors}
        except LookupError as e:
            log.info("waiting for Qt: %s", e)
            return
        self._close_windows()
        self.monitors, self.windows = monitors, windows
        self._load_player()
        self.apply()
        self._tracker.reset(monitors)
        log.info("monitors: %s", monitors)
        if self._debug:
            self.set_debug(True)

    def _load_player(self) -> None:
        store = FrameStore(FRAMES_DIR, self.monitors, win32.cursor_ratio(), self.cfg.effect_scale)
        self.player = Player(self.guard, store, self.windows)

    def _close_windows(self) -> None:
        for pair in self.windows.values():
            for window in pair:
                window.close()
                window.deleteLater()
