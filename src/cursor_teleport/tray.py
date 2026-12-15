"""Tray icon and menu, plus the hidden window that hears about system changes."""
import ctypes
import logging
import os
import subprocess
from ctypes import wintypes
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QActionGroup, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from . import win32
from .config import DATA_DIR, save
from .guardian import quiet_command

ARROW = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]
log = logging.getLogger(__name__)
SIZES = {"Small": 0.75, "Normal": 1.0, "Large": 1.35}

_WM_HOTKEY = 0x0312
_REASONS = {0x007E: "monitors changed", 0x0218: "sleep or wake", 0x02B1: "lock or unlock"}


class SystemWatcher(QWidget):
    """Never shown. Windows reports system changes here, and each one shows the cursor."""

    on_hotkey = None  # called when the toggle hotkey is pressed

    def __init__(self, guard):
        super().__init__()
        self._guard = guard
        # Windows only reports lock and unlock to windows that ask for it.
        ctypes.windll.wtsapi32.WTSRegisterSessionNotification(wintypes.HWND(int(self.winId())), 0)

    def nativeEvent(self, event_type, message):
        code = wintypes.MSG.from_address(int(message)).message
        if code == _WM_HOTKEY and self.on_hotkey:
            self.on_hotkey()
        reason = _REASONS.get(code)
        if reason and hasattr(self, "_guard"):
            self._guard.show(reason)
        return False, 0


def arrow_icon(enabled: bool = True, size: int = 64) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setOpacity(1 if enabled else 0.4)
    p.scale(size / 64, size / 64)
    p.translate(9, 2)
    p.scale(2.6, 2.6)
    p.setPen(QPen(QColor("black"), 1.5))
    p.setBrush(QColor("white"))
    p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ARROW]))
    # An ink droplet falling off the arrow's tail
    drop = QPainterPath(QPointF(13.5, 13))
    drop.cubicTo(13.5, 15.5, 16.6, 17.5, 16.6, 19.4)
    drop.arcTo(10.4, 16.3, 6.2, 6.2, 0, -180)
    drop.cubicTo(10.4, 17.5, 13.5, 15.5, 13.5, 13)
    p.setBrush(QColor("black"))
    p.setPen(QPen(QColor("white"), 0.8))
    p.drawPath(drop)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("white"))
    p.drawEllipse(QPointF(12.3, 19.1), 0.9, 0.9)
    p.end()
    return QIcon(pixmap)


def autostart_command() -> str:
    return subprocess.list2cmdline(quiet_command())


class Tray(QSystemTrayIcon):
    def __init__(self, guard, teleporter, config_file: Path):
        super().__init__()
        self.teleporter, self._cfg, self._file = teleporter, teleporter.cfg, config_file
        self._menu = QMenu()
        self._enabled = self._setting(f"Enabled\t{self._cfg.hotkey_toggle}", "enabled", self._show_state)
        self._setting("Speed lines", "speed_lines")
        self._add_sizes()
        self._setting("Slow-mo demo", "slow_mo")
        self._menu.addAction("Test effect now", teleporter.test_effect)
        self._menu.addSeparator()
        self._menu.addAction("Restore cursor", lambda: guard.show("tray"))
        self._setting("Start with Windows", "start_with_windows", self.update_autostart)
        self._switch(self._menu, "Debug overlay", False, teleporter.set_debug)
        self._menu.addAction("Open log folder", lambda: os.startfile(DATA_DIR))
        self._menu.addSeparator()
        self._menu.addAction("Quit", QApplication.quit)
        self.setContextMenu(self._menu)
        self._show_state()

    def toggle(self) -> None:
        """What the hotkey does."""
        self._enabled.toggle()

    def _show_state(self) -> None:
        self.setIcon(arrow_icon(self._cfg.enabled))
        self.setToolTip("Cursor Teleport" if self._cfg.enabled else "Cursor Teleport (off)")

    def update_autostart(self) -> None:
        """Match the registry to the setting. Policy or antivirus may block it, so only log that."""
        try:
            win32.set_autostart(autostart_command() if self._cfg.start_with_windows else None)
        except OSError as e:
            log.warning("can't change Start with Windows: %s", e)

    def _change(self, name, value) -> None:
        setattr(self._cfg, name, value)
        self.teleporter.apply()
        save(self._file, self._cfg)

    def _setting(self, text, name, after=lambda: None):
        def changed(on):
            self._change(name, on)
            after()

        return self._switch(self._menu, text, getattr(self._cfg, name), changed)

    def _switch(self, menu, text, on, changed):
        action = menu.addAction(text)
        action.setCheckable(True)
        action.setChecked(on)
        action.toggled.connect(changed)
        return action

    def _add_sizes(self) -> None:
        menu, group = self._menu.addMenu("Effect size"), QActionGroup(self)
        for text, scale in SIZES.items():
            # A group also tells the item that gets unticked, so only act on the ticked one.
            action = self._switch(menu, text, scale == self._cfg.effect_scale,
                                  lambda on, scale=scale: on and self._change("effect_scale", scale))
            group.addAction(action)
