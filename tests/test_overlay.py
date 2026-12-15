"""These open small see-through windows on the real monitors. The cursor is never hidden."""
import ctypes
from ctypes import wintypes

import pytest
from PySide6.QtGui import QColor, QPixmap
from test_tray import app  # noqa: F401

from cursor_teleport import win32
from cursor_teleport.overlay import Sprite, SpriteWindow
from cursor_teleport.screens import Rect

pytestmark = pytest.mark.desktop  # places real windows on the real monitors


def window_rect(window):
    r = wintypes.RECT()
    win32.user32.GetWindowRect(wintypes.HWND(int(window.winId())), ctypes.byref(r))
    return Rect(r.left, r.top, r.right, r.bottom)


@pytest.fixture(params=range(len(win32.list_monitors())))
def window(app, request):  # noqa: F811
    monitors = win32.list_monitors()
    w = SpriteWindow(monitors[request.param])
    yield w
    w.hide()


def red_square():
    pixmap = QPixmap(20, 20)
    pixmap.fill(QColor("red"))
    return Sprite(pixmap, (0, 0))


def assert_covers(outer, inner, spare=0):
    assert outer.left <= inner.left and outer.top <= inner.top
    assert outer.right >= inner.right and outer.bottom >= inner.bottom
    assert inner.left - outer.left <= spare and outer.right - inner.right <= spare
    assert inner.top - outer.top <= spare and outer.bottom - inner.bottom <= spare


def test_window_is_placed_in_real_pixels(app, window):  # noqa: F811
    m = window.monitor
    middle = ((m.rect.left + m.rect.right) // 2, (m.rect.top + m.rect.bottom) // 2)
    window.place(middle, 100)
    window.draw([(red_square(), None)])
    app.processEvents()
    half = round(50 * m.scale)
    wanted = Rect(middle[0] - half, middle[1] - half, middle[0] + half, middle[1] + half)
    assert_covers(window_rect(window), wanted, spare=10)  # see-through spare pixels are fine
    assert window.isVisible()


@pytest.mark.parametrize("canvas", range(96, 106))  # sizes that round up and down
def test_window_is_cut_at_its_monitors_edge(app, window, canvas):  # noqa: F811
    m = window.monitor.rect
    for corner in ((m.left, m.top), (m.right, m.bottom)):
        window.place(corner, canvas)
        window.draw([(red_square(), None)])
        app.processEvents()
        assert_covers(m, window_rect(window), spare=10_000)  # not one pixel outside


def test_sprite_lands_on_the_right_pixels(app, window):  # noqa: F811
    m = window.monitor
    anchor = (m.rect.right - 7, m.rect.top + 301)
    window.place(anchor, 100)
    window.draw([(Sprite(red_square().pixmap, (-10, -10)), None)])
    app.processEvents()
    shot, r = window.grab().toImage(), window_rect(window)
    x, y = anchor[0] - r.left, anchor[1] - r.top
    assert shot.pixelColor(x - 9, y - 9).name() == "#ff0000"
    assert shot.pixelColor(x - 12, y - 12).alpha() == 0


def test_window_ignores_mouse_and_focus(app, window):  # noqa: F811
    before = win32.user32.GetForegroundWindow()
    window.place((window.monitor.rect.left + 200, window.monitor.rect.top + 300), 100)
    window.draw([(red_square(), None)])
    app.processEvents()
    style = win32.user32.GetWindowLongPtrW(wintypes.HWND(int(window.winId())), -20)
    for needed in (0x00080000, 0x20, 0x08000000, 0x80, 0x8):  # layered ... topmost
        assert style & needed
    assert win32.user32.GetForegroundWindow() == before
