"""Entry point. The guardian and the rescue must not load Qt, so they come first."""
import sys
import threading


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
    guard = safety.CursorGuard(guardian.SharedState())
    safety.install_hooks(guard)
    threading.Thread(
        target=rescue.ensure_shortcut, args=(rescue.START_MENU, rescue_command()), daemon=True
    ).start()
    return run_app(guard)


def rescue_command() -> list[str]:
    from .guardian import app_command

    command = app_command("--rescue")
    command[0] = command[0].replace("python.exe", "pythonw.exe")  # no console window
    return command


def run_app(guard) -> int:
    from PySide6.QtWidgets import QApplication

    from .tray import SystemWatcher, Tray

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.aboutToQuit.connect(lambda: guard.show("quit"))
    watcher = SystemWatcher(guard)  # noqa: F841  kept alive until the app ends
    tray = Tray(guard)
    tray.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
