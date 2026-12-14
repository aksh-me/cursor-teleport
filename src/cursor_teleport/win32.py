"""Thin wrappers around the Windows calls the app needs."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
kernel32.QueryUnbiasedInterruptTime.argtypes = [ctypes.POINTER(ctypes.c_ulonglong)]


def cursor_pos() -> tuple[int, int]:
    """Cursor position in real pixels (the process must be DPI aware)."""
    p = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(p)):
        raise ctypes.WinError(ctypes.get_last_error())
    return p.x, p.y


def awake_ms() -> int:
    """Milliseconds since boot, not counting sleep. Every process sees the same value."""
    t = ctypes.c_ulonglong()
    kernel32.QueryUnbiasedInterruptTime(ctypes.byref(t))
    return t.value // 10_000
