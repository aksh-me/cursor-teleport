"""Thin wrappers around the Windows calls the app needs."""
import contextlib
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
user32.GetForegroundWindow.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.IsZoomed.argtypes = [wintypes.HWND]
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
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


_GWL_STYLE = -16
_WS_CAPTION = 0x00C00000
_SHELL = {"Progman", "WorkerW", "Shell_TrayWnd"}  # the desktop and the taskbar


def _foreground() -> tuple[str, Rect, bool] | None:
    """The window in front: its class, its rectangle, and whether it's just maximised."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    name, r = ctypes.create_unicode_buffer(256), wintypes.RECT()
    user32.GetClassNameW(hwnd, name, 256)
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    titled = user32.GetWindowLongPtrW(hwnd, _GWL_STYLE) & _WS_CAPTION == _WS_CAPTION
    return name.value, Rect(r.left, r.top, r.right, r.bottom), bool(user32.IsZoomed(hwnd) and titled)


def fullscreen_rects() -> list[Rect]:
    """The monitors that a game or full-screen video in front covers completely."""
    window = _foreground()
    if not window:
        return []
    kind, w, maximised = window
    # Without a taskbar on the monitor, a maximised window covers all of it as well.
    if kind in _SHELL or maximised:
        return []
    rects = [m.rect for m in list_monitors()]
    return [r for r in rects if w.left <= r.left and w.top <= r.top
            and w.right >= r.right and w.bottom >= r.bottom]


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(command: str | None, key: str = RUN_KEY) -> None:
    """Have Windows run command at sign-in, or stop doing so with None."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
        if command:
            winreg.SetValueEx(k, "CursorTeleport", 0, winreg.REG_SZ, command)
        else:
            with contextlib.suppress(FileNotFoundError):
                winreg.DeleteValue(k, "CursorTeleport")


_MODIFIERS = {"ALT": 1, "CTRL": 2, "SHIFT": 4, "WIN": 8}
_NO_REPEAT = 0x4000


def register_hotkey(hwnd: int, text: str) -> bool:
    """Send WM_HOTKEY to the window for e.g. "Ctrl+Alt+T". False if it's invalid or already taken."""
    *modifiers, key = (part.strip().upper() for part in text.split("+"))
    if not modifiers or not set(modifiers) <= set(_MODIFIERS) or not (
            len(key) == 1 and key.isascii() and key.isalnum()):
        return False
    flags = sum(_MODIFIERS[m] for m in set(modifiers))
    return bool(user32.RegisterHotKey(hwnd, 1, flags | _NO_REPEAT, ord(key)))
