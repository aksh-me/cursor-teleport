"""A tiny second process that brings the cursor back if the app can't.

The app writes "show the cursor by this time" into shared memory before hiding.
If the app dies, or is still hiding well past that time, the guardian steps in.
It must stay free of Qt so it starts fast and stays small.
"""
import mmap
import struct
import subprocess
import sys
from collections.abc import Callable

from . import win32

GRACE_MS = 400  # extra time for the app's own watchdog to act first


class SharedState:
    """Two numbers shared between processes. Windows drops them with the last user."""

    def __init__(self, name: str = "CursorTeleport"):
        self._map = mmap.mmap(-1, 16, tagname=f"Local\\{name}")

    @property
    def app_pid(self) -> int:
        return struct.unpack_from("<q", self._map, 0)[0]

    @app_pid.setter
    def app_pid(self, pid: int) -> None:
        struct.pack_into("<q", self._map, 0, pid)

    @property
    def deadline_ms(self) -> int:
        """When the cursor must be visible again, in win32.awake_ms() time. 0 = not hidden."""
        return struct.unpack_from("<q", self._map, 8)[0]

    @deadline_ms.setter
    def deadline_ms(self, ms: int) -> None:
        struct.pack_into("<q", self._map, 8, ms)


def run(app_pid: int, state: SharedState, show: Callable[[], bool], poll_ms: int = 100) -> str:
    """Watch the app until it ends or freezes, then show the cursor."""
    handle = win32.open_process(app_pid)
    result = "app_gone"
    try:
        while handle and win32.still_running(handle, poll_ms):
            deadline = state.deadline_ms
            if deadline and win32.awake_ms() > deadline + GRACE_MS:
                win32.end_process(app_pid)
                result = "app_frozen"
                break
    finally:
        if handle:
            win32.kernel32.CloseHandle(handle)
        show()
    return result


def app_command(*switches: str) -> list[str]:
    """The command that starts this program again with the given switches."""
    if getattr(sys, "frozen", False):
        return [sys.executable, *switches]
    return [sys.executable, "-m", "cursor_teleport", *switches]


def quiet_command(*switches: str) -> list[str]:
    """The same command without a console window, for Windows to run by itself."""
    exe, *rest = app_command(*switches)
    return [exe.replace("python.exe", "pythonw.exe"), *rest]


def start(app_pid: int) -> subprocess.Popen:
    return subprocess.Popen(
        app_command("--guardian", str(app_pid)), creationflags=subprocess.CREATE_NO_WINDOW
    )
