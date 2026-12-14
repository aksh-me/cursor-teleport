import winreg

import pytest

from cursor_teleport import guardian, win32

KEY = r"Software\CursorTeleportTest"  # never the real Run key


@pytest.fixture(autouse=True)
def key():
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY).Close()
    yield
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, KEY)


def saved():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
        try:
            return winreg.QueryValueEx(k, "CursorTeleport")[0]
        except FileNotFoundError:
            return None


def test_autostart_writes_and_removes():
    win32.set_autostart(r'"C:\My Apps\app.exe"', KEY)
    assert saved() == r'"C:\My Apps\app.exe"'
    win32.set_autostart(None, KEY)
    assert saved() is None
    win32.set_autostart(None, KEY)  # already gone


def test_command_opens_no_console_window():
    assert guardian.quiet_command()[0].endswith("pythonw.exe")
    assert guardian.quiet_command("--rescue")[-1] == "--rescue"
