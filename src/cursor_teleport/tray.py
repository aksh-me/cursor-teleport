"""Tray icon and menu, plus the hidden window that hears about system changes."""
import ctypes
import os
from ctypes import wintypes

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from .config import DATA_DIR

ARROW = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]

_REASONS = {0x007E: "monitors changed", 0x0218: "sleep or wake", 0x02B1: "lock or unlock"}


class SystemWatcher(QWidget):
    """Never shown. Windows sends its messages here, and each one shows the cursor."""

    def __init__(self, guard):
        super().__init__()
        self._guard = guard
        # Windows only reports lock and unlock to windows that ask for it.
        ctypes.windll.wtsapi32.WTSRegisterSessionNotification(wintypes.HWND(int(self.winId())), 0)

    def nativeEvent(self, event_type, message):
        reason = _REASONS.get(wintypes.MSG.from_address(int(message)).message)
        if reason and hasattr(self, "_guard"):
            self._guard.show(reason)
        return False, 0


def arrow_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(14, 4)
    p.scale(2.7, 2.7)
    p.setPen(QPen(QColor("black"), 1.5))
    p.setBrush(QColor("white"))
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ARROW]))
    p.end()
    return QIcon(pixmap)


class Tray(QSystemTrayIcon):
    def __init__(self, guard, teleporter):
        super().__init__(arrow_icon())
        self.setToolTip("Cursor Teleport")
        self._menu = QMenu()
        self._menu.addAction("Test effect now", teleporter.test_effect)
        self._switch("Speed lines", teleporter.set_speed_lines, on=True)
        self._switch("Slow-mo demo", teleporter.set_slow)
        self._menu.addSeparator()
        self._menu.addAction("Restore cursor", lambda: guard.show("tray"))
        self._switch("Debug overlay", teleporter.set_debug)
        self._menu.addAction("Open log folder", lambda: os.startfile(DATA_DIR))
        self._menu.addSeparator()
        self._menu.addAction("Quit", QApplication.quit)
        self.setContextMenu(self._menu)

    def _switch(self, text, changed, on=False):
        action = self._menu.addAction(text)
        action.setCheckable(True)
        action.setChecked(on)
        action.toggled.connect(changed)
