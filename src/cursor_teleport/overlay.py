"""See-through windows that draw on top of everything and never react to the mouse."""
from dataclasses import dataclass
from fractions import Fraction

from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QWidget

from . import win32
from .screens import Crossing, Monitor, Point, Rect


@dataclass(frozen=True)
class Sprite:
    pixmap: QPixmap  # already at the monitor's scale
    offset: tuple[float, float]  # its top-left corner from the anchor, in real pixels


class _ClickThroughWindow(QWidget):
    """Belongs to one monitor. Never shown outside it, so its scaling never changes."""

    def __init__(self, monitor: Monitor):
        flag = Qt.WindowType
        super().__init__(None, flag.FramelessWindowHint | flag.WindowStaysOnTopHint | flag.Tool
                         | flag.WindowTransparentForInput | flag.WindowDoesNotAcceptFocus)
        self.monitor = monitor
        for attribute in (Qt.WidgetAttribute.WA_TranslucentBackground,
                          Qt.WidgetAttribute.WA_ShowWithoutActivating,
                          Qt.WidgetAttribute.WA_NoSystemBackground):
            self.setAttribute(attribute)
        # Qt and Windows agree on where a screen starts, just not on its size.
        origin = QPoint(monitor.rect.left, monitor.rect.top)
        screen = next((s for s in QGuiApplication.screens() if s.geometry().topLeft() == origin), None)
        if screen is None:
            raise LookupError(f"Qt doesn't know {monitor.name} yet")
        self.setScreen(screen)
        self.setGeometry(QRect(origin, origin + QPoint(9, 9)))
        self._hwnd = int(self.winId())
        win32.make_click_through(self._hwnd)

    def show_at(self, rect: Rect) -> None:
        win32.place_on_top(self._hwnd, rect)
        if not self.isVisible():
            self.show()
            win32.place_on_top(self._hwnd, rect)  # Qt moves the window when showing it

    def painter(self) -> QPainter:
        """A painter that works in real pixels, starting at the window's corner."""
        p = QPainter(self)
        p.scale(1 / self.devicePixelRatio(), 1 / self.devicePixelRatio())
        return p


def _cut(start: int, end: int, low: int, high: int, scale: float) -> tuple[int, int]:
    """Cut a range to low..high, then widen it to a length Qt can hold exactly.

    Qt keeps sizes in whole logical pixels, so at 125% a 62 px window would become 63 px
    and could show on the next monitor. Multiples of 5 px are exact there. The spare
    pixels are see-through and always on the inside.
    """
    start, end = max(start, low), min(end, high)
    if start >= end:
        return start, end
    step = Fraction(scale).limit_denominator(100).numerator
    length = -(-(end - start) // step) * step
    start = min(start, high - length)
    return start, start + length


class SpriteWindow(_ClickThroughWindow):
    """Shows sprites around an anchor point, cut at the monitor's edge."""

    def __init__(self, monitor: Monitor):
        super().__init__(monitor)
        self._layers, self._opacity, self._anchor, self._rect = [], 1.0, (0, 0), None

    def place(self, anchor: Point, canvas: float) -> None:
        """Make room for `canvas` logical px of ink, centred on the anchor."""
        half = round(canvas * self.monitor.scale / 2)
        left, top, m = anchor[0] - half, anchor[1] - half, self.monitor.rect
        x0, x1 = _cut(left, left + 2 * half, m.left, m.right, self.monitor.scale)
        y0, y1 = _cut(top, top + 2 * half, m.top, m.bottom, self.monitor.scale)
        self._rect = Rect(x0, y0, x1, y1)
        self._anchor = anchor[0] - x0, anchor[1] - y0

    def draw(self, layers: list, opacity: float = 1.0) -> None:
        """Each layer is (Sprite, matrix or None). A matrix is (m11, m12, m21, m22) around the anchor."""
        r = self._rect
        if r.left >= r.right or r.top >= r.bottom:  # the anchor is far off this monitor
            self.hide()
            return
        self._layers, self._opacity = layers, opacity
        self.show_at(r)
        self.update()

    def paintEvent(self, _event):
        p = self.painter()
        p.setOpacity(self._opacity)
        p.translate(*self._anchor)
        for sprite, matrix in self._layers:
            p.save()
            if matrix:
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                p.setTransform(QTransform(*matrix, 0, 0), True)
            p.drawPixmap(QPointF(*sprite.offset), sprite.pixmap)
            p.restore()
        p.end()


class _DebugWindow(_ClickThroughWindow):
    def __init__(self, monitor: Monitor):
        super().__init__(monitor)
        self.dots: list[tuple[Point, str]] = []

    def paintEvent(self, _event):
        m, r = self.monitor, self.monitor.rect
        p = self.painter()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#ff8800"), 4))
        p.drawRect(2, 2, r.right - r.left - 4, r.bottom - r.top - 4)
        font = QFont("Segoe UI")
        font.setPixelSize(round(16 * m.scale))
        p.setFont(font)
        p.drawText(20, round(40 * m.scale),
                   f"{m.name}   x {r.left}..{r.right}   y {r.top}..{r.bottom}   {m.scale:.0%}")
        p.setPen(QPen(QColor("white"), 2))
        for (x, y), colour in self.dots:
            p.setBrush(QColor(colour))
            p.drawEllipse(QPointF(x - r.left, y - r.top), 8 * m.scale, 8 * m.scale)
        p.end()


class DebugOverlay:
    """Monitor outlines, plus a red dot where the cursor left and a green one where it arrived."""

    def __init__(self, monitors: list[Monitor]):
        self._windows = {m: _DebugWindow(m) for m in monitors}
        for m, window in self._windows.items():
            window.show_at(m.rect)

    def mark(self, crossing: Crossing) -> None:
        for window in self._windows.values():
            window.dots.clear()
        self._windows[crossing.src].dots.append((crossing.exit_point, "red"))
        self._windows[crossing.dst].dots.append((crossing.entry_point, "lime"))
        for window in self._windows.values():
            window.update()

    def close(self) -> None:
        for window in self._windows.values():
            window.close()
            window.deleteLater()
