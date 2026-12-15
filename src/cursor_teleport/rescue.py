"""Emergency restore: end the app and show the cursor.

A Start Menu shortcut runs this with Ctrl+Alt+Shift+C, even when the app is closed.
"""
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from . import cursor_hide, win32
from .guardian import SharedState, app_command

SHORTCUT = "Restore cursor.lnk"
START_MENU = Path(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs")

# Values go in through environment variables, so paths need no quoting.
_MAKE_SHORTCUT = """
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:CT_LNK)
$s.TargetPath = $env:CT_EXE
$s.Arguments = $env:CT_ARGS
$s.WorkingDirectory = $env:CT_DIR
$s.Hotkey = 'CTRL+ALT+SHIFT+C'
$s.Description = 'Bring back the mouse cursor and close Cursor Teleport'
$s.Save()
"""


def command() -> list[str]:
    """The command line that runs the rescue, without a console window."""
    exe, *switches = app_command("--rescue")
    return [exe.replace("python.exe", "pythonw.exe"), *switches]


def run(state: SharedState, show: Callable[[], bool] = cursor_hide.show) -> bool:
    """Returns True if a running app had to be ended."""
    pid = state.app_pid
    ended = bool(pid) and win32.end_process(pid)
    show()
    state.deadline_ms = 0
    return ended


def ensure_shortcut(start_menu: Path, target: list[str]) -> bool:
    """Create or update the rescue shortcut. Returns True if it wrote one. Takes ~0.5 s."""
    link = start_menu / SHORTCUT
    folder, arguments = str(Path(target[0]).parent), subprocess.list2cmdline(target[1:])
    if link.exists():
        content = link.read_bytes()
        # A .lnk stores its folder and arguments as plain UTF-16 text.
        if all(text.encode("utf-16-le") in content for text in (folder, arguments)):
            return False
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", _MAKE_SHORTCUT],
        env={**os.environ, "CT_LNK": str(link), "CT_EXE": target[0],
             "CT_ARGS": arguments, "CT_DIR": folder},
        creationflags=subprocess.CREATE_NO_WINDOW, check=True, capture_output=True,
    )
    return True
