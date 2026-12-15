from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from cursor_teleport import tray, win32
from cursor_teleport.config import Config, load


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


@pytest.mark.desktop  # needs real Windows windows
@pytest.mark.parametrize("message", [0x007E, 0x0218, 0x02B1])  # display, power, lock/unlock
def test_system_changes_show_the_cursor(app, message):
    guard = FakeGuard()
    watcher = tray.SystemWatcher(guard)
    win32.user32.SendMessageW(int(watcher.winId()), message, 0, 0)
    assert len(guard.reasons) == 1


@pytest.mark.desktop  # needs real Windows windows
def test_hotkey_message_calls_the_callback(app):
    watcher, pressed = tray.SystemWatcher(FakeGuard()), []
    watcher.on_hotkey = lambda: pressed.append(1)
    win32.user32.SendMessageW(int(watcher.winId()), 0x0312, 1, 0)
    assert pressed == [1]


@pytest.mark.desktop  # needs real Windows windows
def test_hotkey_taken_by_another_program_is_reported_not_fatal(app):
    first, second = QWidget(), QWidget()
    assert win32.register_hotkey(int(first.winId()), "Ctrl+Alt+Shift+9")
    assert not win32.register_hotkey(int(second.winId()), "ctrl + alt + shift + 9")
    first.destroy()


@pytest.mark.parametrize("text", ["", "T", "Ctrl+", "Ctrl+Alt", "Ctrl+Banana", "Ctrl+Alt+T+U", "Ctrl+\u00e9"])
def test_nonsense_hotkey_is_refused(app, text):
    assert not win32.register_hotkey(int(QWidget().winId()), text)


class FakeTeleporter:
    def __init__(self):
        self.cfg, self.applied = Config(), 0

    def apply(self):
        self.applied += 1

    def test_effect(self):
        pass

    def set_debug(self, on):
        pass


@pytest.fixture
def menu(app, tmp_path, monkeypatch):
    autostart = []
    monkeypatch.setattr(win32, "set_autostart", autostart.append)
    t = tray.Tray(FakeGuard(), FakeTeleporter(), tmp_path / "config.json")
    actions = {a.text().split("\t")[0]: a for a in t.contextMenu().actions()}
    actions |= {a.text(): a for a in actions["Effect size"].menu().actions()}
    return SimpleNamespace(tray=t, actions=actions, path=tmp_path / "config.json", autostart=autostart)


@pytest.mark.parametrize("text,changed", [
    ("Enabled", {"enabled": False}), ("Speed lines", {"speed_lines": False}),
    ("Slow-mo demo", {"slow_mo": True}), ("Large", {"effect_scale": 1.35}),
    ("Small", {"effect_scale": 0.75}), ("Start with Windows", {"start_with_windows": True}),
])
def test_menu_items_apply_and_save(menu, text, changed):
    menu.actions[text].trigger()
    assert menu.tray.teleporter.applied == 1
    assert load(menu.path) == Config(**changed)


def test_menu_shows_the_current_settings(menu):
    on = {text for text, a in menu.actions.items() if a.isChecked()}
    assert on == {"Enabled", "Speed lines", "Normal"}


def test_toggle_turns_it_off_and_on(menu):
    menu.tray.toggle()
    assert not load(menu.path).enabled and "off" in menu.tray.toolTip()
    menu.tray.toggle()
    assert load(menu.path).enabled and "off" not in menu.tray.toolTip()


def test_start_with_windows_sets_and_clears_the_command(menu):
    menu.actions["Start with Windows"].trigger()
    menu.actions["Start with Windows"].trigger()
    assert "cursor_teleport" in menu.autostart[0] and menu.autostart[1] is None


def test_blocked_registry_is_logged_not_fatal(menu, monkeypatch, caplog):
    def blocked(command):
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(win32, "set_autostart", blocked)
    menu.tray.update_autostart()
    assert "Start with Windows" in caplog.text


@pytest.mark.desktop  # needs real Windows windows
def test_other_messages_are_ignored(app):
    guard = FakeGuard()
    watcher = tray.SystemWatcher(guard)
    win32.user32.SendMessageW(int(watcher.winId()), 0x0000, 0, 0)
    assert guard.reasons == []
