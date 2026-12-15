"""Ties it together: polls the cursor, spots crossings and starts the effect."""
import logging
import time

from PySide6.QtCore import QObject, Qt, QTimer

from . import win32
from .config import FRAMES_DIR
from .frames import FrameStore
from .overlay import DebugOverlay, SpriteWindow
from .player import Player, Windows
from .screens import Crossing, facing_edges
from .tracker import Event, Tracker

log = logging.getLogger(__name__)
POLL_MS = 8
LAYOUT_CHECK_MS = 1000


class Teleporter(QObject):
    def __init__(self, guard):
        super().__init__()
        self.guard = guard
        self.monitors, self.windows, self.player = [], {}, None
        self._slow, self._speed_lines = 1, True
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
        pos = win32.cursor_pos()
        event = self._tracker.sample(time.perf_counter() * 1000, pos)
        if event:
            c = event.crossing
            log.info("crossing: %s %s -> %s %s, %.0f px/s",
                     c.exit_edge, c.exit_point, c.entry_edge, c.entry_point, event.speed)
            if self._debug:
                self._debug.mark(c)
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
        """Play the effect from the tray, on the first pair of neighbouring monitors."""
        pairs = sorted(facing_edges(self.monitors), key=lambda p: p[0].name)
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

    def set_slow(self, on: bool) -> None:
        self._slow = self.player.slow = 4 if on else 1

    def set_speed_lines(self, on: bool) -> None:
        self._speed_lines = self.player.speed_lines = on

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
        store = FrameStore(FRAMES_DIR, monitors, win32.cursor_ratio())
        self.player = Player(self.guard, store, windows)
        self.player.slow, self.player.speed_lines = self._slow, self._speed_lines
        self._tracker.reset(monitors)
        log.info("monitors: %s", monitors)
        if self._debug:
            self.set_debug(True)

    def _close_windows(self) -> None:
        for pair in self.windows.values():
            for window in pair:
                window.close()
                window.deleteLater()
