"""Thin wrappers around the Windows calls the app needs."""
import ctypes
from ctypes import wintypes

from .screens import Monitor, Rect

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shcore = ctypes.WinDLL("shcore")

user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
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
