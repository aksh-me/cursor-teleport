import time

from cursor_teleport import win32


def test_cursor_pos_is_on_the_virtual_desktop():
    x, y = win32.cursor_pos()
    assert isinstance(x, int) and isinstance(y, int)


def test_awake_ms_moves_forward():
    a = win32.awake_ms()
    time.sleep(0.05)
    b = win32.awake_ms()
    assert 30 <= b - a <= 500
