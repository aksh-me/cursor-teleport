"""Ties it together: polls the cursor, spots crossings and starts the effect."""
import logging
import time

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap

from . import win32
from .overlay import DebugOverlay, Sprite, SpriteWindow
from .tracker import Tracker

log = logging.getLogger(__name__)
POLL_MS = 8
LAYOUT_CHECK_MS = 1000


class Teleporter(QObject):
    def __init__(self, guard):
        super().__init__()
        self.guard = guard
        self.monitors, self.windows = [], {}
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
        event = self._tracker.sample(time.perf_counter() * 1000, win32.cursor_pos())
        if event:
            c = event.crossing
            log.info("crossing: %s %s -> %s %s, %.0f px/s",
                     c.exit_edge, c.exit_point, c.entry_edge, c.entry_point, event.speed)
            self._placeholder(c)
            if self._debug:
                self._debug.mark(c)

    def check_layout(self) -> None:
        monitors = win32.list_monitors()
        if monitors != self.monitors:
            self.guard.show("monitors changed")
            self._build(monitors)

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
        for window in self.windows.values():
            window.close()

    def _build(self, monitors) -> None:
        """Make everything that belongs to a monitor. If Qt is behind, leave it for the next check."""
        try:
            windows = {m: SpriteWindow(m) for m in monitors}
        except LookupError as e:
            log.info("waiting for Qt: %s", e)
            return
        for window in self.windows.values():
            window.close()
        self.monitors, self.windows = monitors, windows
        self._tracker.reset(monitors)
        log.info("monitors: %s", monitors)
        if self._debug:
            self.set_debug(True)

    def _placeholder(self, crossing) -> None:
        """A plain circle at both points, until the ink exists."""
        for monitor, point in ((crossing.src, crossing.exit_point), (crossing.dst, crossing.entry_point)):
            window = self.windows[monitor]
            window.place(point, 100)
            window.draw(Sprite(_circle(round(100 * monitor.scale)), (0, 0)))
            QTimer.singleShot(300, window, window.hide)


def _circle(size: int) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor("black"), size / 25))
    p.setBrush(QColor("white"))
    p.drawEllipse(size // 10, size // 10, size * 8 // 10, size * 8 // 10)
    p.end()
    return pixmap
