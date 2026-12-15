import subprocess

from cursor_teleport import rescue
from cursor_teleport.win32 import is_running

TARGET = [r"C:\Some Folder\app.exe", "-m", "cursor_teleport", "--rescue"]


def read_shortcut(path):
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);"
        "$s.Hotkey; $s.TargetPath; $s.Arguments"
    )
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        env={**rescue.os.environ, "LNK": str(path)}, capture_output=True, text=True, check=True,
    )
    return r.stdout.splitlines()


def test_rescue_ends_running_app_then_shows(child, state, spy):
    state.app_pid = child.real_pid
    assert rescue.run(state, show=spy) is True
    assert not is_running(child.real_pid)
    assert spy.calls == 1


def test_rescue_works_with_no_app_running(state, spy):
    state.deadline_ms = 1
    assert rescue.run(state, show=spy) is False
    assert spy.calls == 1
    assert state.deadline_ms == 0


def test_shortcut_has_rescue_key(tmp_path):
    assert rescue.ensure_shortcut(tmp_path, TARGET) is True
    hotkey, target, arguments = read_shortcut(tmp_path / "Restore cursor.lnk")
    assert hotkey == "Alt+Ctrl+Shift+C"
    assert target == TARGET[0]
    assert arguments == "-m cursor_teleport --rescue"


def test_shortcut_not_rewritten_when_target_unchanged(tmp_path):
    rescue.ensure_shortcut(tmp_path, TARGET)
    assert rescue.ensure_shortcut(tmp_path, TARGET) is False


def test_shortcut_rewritten_when_app_folder_moved(tmp_path):
    rescue.ensure_shortcut(tmp_path, TARGET)
    moved = [r"D:\New Place\app.exe", *TARGET[1:]]
    assert rescue.ensure_shortcut(tmp_path, moved) is True
    assert read_shortcut(tmp_path / "Restore cursor.lnk")[1] == moved[0]
