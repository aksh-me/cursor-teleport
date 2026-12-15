"""The hide/show switch for the mouse cursor.

Only safety.CursorGuard, the guardian and the rescue may use this module.
Windows shows the cursor again by itself when the process that hid it ends.
"""
import ctypes
from ctypes import wintypes

_dll = None


def _magnification():
    """Load and start Magnification.dll once. Returns None if Windows refuses."""
    global _dll
    if _dll is None:
        try:
            dll = ctypes.WinDLL("Magnification.dll")
            dll.MagShowSystemCursor.argtypes = [wintypes.BOOL]
            if dll.MagInitialize():
                _dll = dll
        except (OSError, AttributeError):
            pass
    return _dll


def hide() -> bool:
    dll = _magnification()
    return bool(dll and dll.MagShowSystemCursor(False))


def show() -> bool:
    dll = _magnification()
    return bool(dll and dll.MagShowSystemCursor(True))
