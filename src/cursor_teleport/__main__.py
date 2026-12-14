"""Entry point. The guardian and the rescue must not load Qt, so they come first."""
import logging
import sys
import threading
from logging.handlers import RotatingFileHandler


def main(args: list[str]) -> int:
    from . import cursor_hide, guardian, rescue

    if args[:1] == ["--guardian"]:
        guardian.run(int(args[1]), guardian.SharedState(), cursor_hide.show)
        return 0
    if args[:1] == ["--rescue"]:
        rescue.run(guardian.SharedState())
        return 0

    from . import safety

    if not safety.claim_single_instance():
        return 0
    start_log()
    guard = safety.CursorGuard(guardian.SharedState())
    safety.install_hooks(guard)
    threading.Thread(
        target=rescue.ensure_shortcut, args=(rescue.START_MENU, rescue.command()), daemon=True
    ).start()
    return run_app(guard)


def start_log() -> None:
    from .config import DATA_DIR

    DATA_DIR.mkdir(exist_ok=True)
    handler = RotatingFileHandler(DATA_DIR / "log.txt", maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def run_app(guard) -> int:
    from PySide6.QtWidgets import QApplication

    from . import config, win32
    from .app import Teleporter
    from .tray import SystemWatcher, Tray, autostart_command

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.aboutToQuit.connect(lambda: guard.show("quit"))
    watcher = SystemWatcher(guard)
    cfg = config.load(config.CONFIG_FILE)
    tray = Tray(guard, Teleporter(guard, cfg), config.CONFIG_FILE)
    tray.show()
    watcher.on_hotkey = tray.toggle
    if not win32.register_hotkey(int(watcher.winId()), cfg.hotkey_toggle):
        logging.warning("can't use the hotkey %s: invalid, or taken by another program", cfg.hotkey_toggle)
    if cfg.start_with_windows:
        win32.set_autostart(autostart_command())  # in case the app was moved
    return app.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
