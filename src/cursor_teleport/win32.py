"""Thin wrappers around the Windows calls the app needs."""
import ctypes
import winreg
from ctypes import wintypes

from .screens import Monitor, Rect

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shcore = ctypes.WinDLL("shcore")

user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
kernel32.QueryUnbiasedInterruptTime.argtypes = [ctypes.POINTER(ctypes.c_ulonglong)]
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE

_SYNCHRONIZE = 0x00100000
_PROCESS_TERMINATE = 0x0001
_WAIT_TIMEOUT = 0x102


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


def open_process(pid: int) -> int | None:
    """A handle that can wait for and end the process, or None if it's gone."""
    return kernel32.OpenProcess(_SYNCHRONIZE | _PROCESS_TERMINATE, False, pid)


def still_running(handle: int, wait_ms: int = 0) -> bool:
    """Wait up to wait_ms for the process to end. True if it's still running."""
    return kernel32.WaitForSingleObject(handle, wait_ms) == _WAIT_TIMEOUT


def is_running(pid: int) -> bool:
    handle = open_process(pid)
    if not handle:
        return False
    try:
        return still_running(handle)
    finally:
        kernel32.CloseHandle(handle)


def end_process(pid: int) -> bool:
    """End a process and wait for it to go. False if it wasn't running."""
    handle = open_process(pid)
    if not handle:
        return False
    try:
        if not still_running(handle):
            return False
        kernel32.TerminateProcess(handle, 1)
        still_running(handle, 2000)
        return True
    finally:
        kernel32.CloseHandle(handle)


class _MonitorInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT),
        ("flags", wintypes.DWORD), ("device", wintypes.WCHAR * 32),
    ]


_MonitorCallback = ctypes.WINFUNCTYPE(
    wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM
)


def list_monitors() -> list[Monitor]:
    """All monitors in real pixels (the process must be DPI aware, which Qt takes care of)."""
    found = []

    def add(handle, _dc, _rect, _param):
        info = _MonitorInfo(size=ctypes.sizeof(_MonitorInfo))
        user32.GetMonitorInfoW(wintypes.HMONITOR(handle), ctypes.byref(info))
        dpi, _ = wintypes.UINT(), wintypes.UINT()
        shcore.GetDpiForMonitor(wintypes.HMONITOR(handle), 0, ctypes.byref(dpi), ctypes.byref(_))
        r = info.monitor
        found.append(Monitor(info.device, Rect(r.left, r.top, r.right, r.bottom), dpi.value / 96))
        return True

    user32.EnumDisplayMonitors(None, None, _MonitorCallback(add), 0)
    return found


_GWL_EXSTYLE = -20
# layered, transparent to the mouse, never activated, not in Alt-Tab or the taskbar, topmost
_OVERLAY_STYLE = 0x00080000 | 0x20 | 0x08000000 | 0x80 | 0x8
_HWND_TOPMOST = -1
_SWP_NOACTIVATE = 0x10


def make_click_through(hwnd: int) -> None:
    style = user32.GetWindowLongPtrW(hwnd, _GWL_EXSTYLE)
    user32.SetWindowLongPtrW(hwnd, _GWL_EXSTYLE, style | _OVERLAY_STYLE)


def place_on_top(hwnd: int, rect: Rect) -> None:
    """Move a window to rect, in real pixels, above everything else and without focus."""
    user32.SetWindowPos(hwnd, _HWND_TOPMOST, rect.left, rect.top,
                        rect.right - rect.left, rect.bottom - rect.top, _SWP_NOACTIVATE)


def mouse_button_down() -> bool:
    """True while the left or right button is held."""
    return any(user32.GetAsyncKeyState(key) < 0 for key in (0x01, 0x02))


def cursor_ratio() -> float:
    """The user's cursor size compared with the Windows default of 32."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Cursors") as key:
            return max(winreg.QueryValueEx(key, "CursorBaseSize")[0], 16) / 32
    except OSError:
        return 1.0
