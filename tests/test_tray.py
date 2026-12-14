import pytest
from PySide6.QtWidgets import QApplication

from cursor_teleport import tray, win32


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


class FakeGuard:
    def __init__(self):
        self.reasons = []

    def show(self, reason):
        self.reasons.append(reason)

    def hide(self, limit_ms):
        return True


@pytest.mark.parametrize("message", [0x007E, 0x0218, 0x02B1])  # display, power, lock/unlock
def test_system_changes_show_the_cursor(app, message):
    guard = FakeGuard()
    watcher = tray.SystemWatcher(guard)
    win32.user32.SendMessageW(int(watcher.winId()), message, 0, 0)
    assert len(guard.reasons) == 1


def test_other_messages_are_ignored(app):
    guard = FakeGuard()
    watcher = tray.SystemWatcher(guard)
    win32.user32.SendMessageW(int(watcher.winId()), 0x0000, 0, 0)
    assert guard.reasons == []
