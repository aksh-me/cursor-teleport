"""Guided safety test. It HIDES THE REAL CURSOR, then breaks things on purpose.

    .venv\\Scripts\\python tools\\safety_drill.py          the real test
    .venv\\Scripts\\python tools\\safety_drill.py --dry    same steps, nothing is hidden

Run it from your own terminal. Keep the mouse over the drill window and answer with Y or N.
Every hidden moment is limited, and closing this program also brings the cursor back.
"""
import argparse
import subprocess
import sys
import time
import tkinter as tk

from cursor_teleport import cursor_hide, guardian, rescue, win32
from cursor_teleport.__main__ import rescue_command
from cursor_teleport.safety import CursorGuard, claim_single_instance

RED, GREEN, GREY, BLUE = "#a01818", "#177a2b", "#333333", "#1f4e9e"


class DryBackend:
    hide = show = staticmethod(lambda: True)


def fake_app(limit_ms: int, dry: bool) -> None:
    """A stand-in for the app: hides the cursor, then does nothing more."""
    guard = CursorGuard(guardian.SharedState(), DryBackend if dry else cursor_hide)
    time.sleep(0.5)  # let the guardian start
    ok = guard.hide(limit_ms)
    print(guard._state.app_pid, guard._guardian.pid, ok, flush=True)
    time.sleep(limit_ms / 1000 + 4)


class Drill:
    def __init__(self, dry: bool):
        self.dry, self.results, self.keys, self.app = dry, [], [], None
        self.state = guardian.SharedState()
        self.root = tk.Tk()
        self.root.title("Cursor Teleport safety drill")
        self.root.attributes("-topmost", True)
        self.root.geometry("820x340+300+200")
        self.label = tk.Label(self.root, font=("Segoe UI", 20, "bold"), fg="white", wraplength=780)
        self.label.pack(fill="both", expand=True)
        self.root.bind("<Key>", lambda e: self.keys.append(e.char.lower()))

    def show(self, text, colour=GREY):
        self.label.config(text=text, bg=colour)
        self.root.update()

    def wait(self, seconds, until=lambda: False):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            self.root.update()
            time.sleep(0.01)
        return until()

    def ask(self, name, question):
        self.keys.clear()
        self.show(f"{question}\n\nPress Y or N", BLUE)
        self.root.focus_force()
        if self.dry:
            self.wait(0.5)
            self.keys.append("y")
        self.wait(60, lambda: any(k in ("y", "n") for k in self.keys))
        self.record(name, "y" in self.keys)

    def record(self, name, passed, note=""):
        self.results.append((name, passed))
        print(f"{'PASS' if passed else 'FAIL'}  {name}  {note}", flush=True)

    def hide(self, name, limit_ms):
        """Start a stand-in app that hides the cursor."""
        self.show(f"Next: {name}\n\nKeep the mouse moving over this window")
        self.wait(0.5 if self.dry else 3)
        command = [sys.executable, __file__, "--fake-app", str(limit_ms)]
        self.app = subprocess.Popen(
            command + (["--dry"] if self.dry else []), stdout=subprocess.PIPE, text=True
        )
        pid, guard_pid, ok = self.app.stdout.readline().split()
        if ok != "True":
            raise SystemExit("Windows refused to hide the cursor. Stopping.")
        self.show(f"{name}\n\nThe cursor should be HIDDEN", RED)
        return int(pid), int(guard_pid)

    def stop_app(self):
        if self.app:
            win32.end_process(self.state.app_pid)
            self.app.wait(5)
            self.app = None

    def run(self):
        back = "Did the cursor vanish on red and come back on green?"
        shown = lambda: self.state.deadline_ms == 0  # noqa: E731

        name = "1. The app's own timer brings it back"
        pid, _ = self.hide(name, 1500)
        self.wait(4, shown)
        self.show("The app is still running.\n\nThe cursor should be BACK", GREEN)
        self.wait(2)
        alive = win32.is_running(pid)
        self.ask(name, back)
        self.record("1b. Timer did it without ending the app", alive)
        self.stop_app()

        name = "2. The app is killed"
        pid, _ = self.hide(name, 6000)
        self.wait(1.5)
        win32.end_process(pid)
        self.show("The app was KILLED.\n\nThe cursor should be BACK", GREEN)
        self.wait(2)
        self.ask(name, back)
        self.stop_app()

        name = "3. The app freezes"
        pid, _ = self.hide(name, 675)
        started = time.monotonic()
        suspend(pid)
        ended = self.wait(5, lambda: not win32.is_running(pid))
        took = time.monotonic() - started
        self.show("The guardian ended the frozen app.\n\nThe cursor should be BACK", GREEN)
        self.wait(2)
        self.ask(name, back)
        self.record("3b. Freeze fixed within 2 s", ended and took < 2, f"{took:.1f} s")
        self.stop_app()

        name = "4. The guardian AND the app are killed"
        pid, guard_pid = self.hide(name, 6000)
        self.wait(1)
        win32.end_process(guard_pid)
        win32.end_process(pid)
        self.show("Both were KILLED.\n\nThe cursor should be BACK", GREEN)
        self.wait(2)
        self.ask(name, back)
        self.stop_app()

        if not self.dry:
            rescue.ensure_shortcut(rescue.START_MENU, rescue_command())
        name = "5. Rescue key, app running"
        pid, _ = self.hide(name, 20_000)
        self.show(f"{name}\n\nThe cursor is HIDDEN. Press Ctrl+Alt+Shift+C", RED)
        if self.dry:
            subprocess.run(rescue_command(), check=True)
        ended = self.wait(15, lambda: not win32.is_running(pid))
        self.stop_app()
        self.record(name, ended)
        self.show("The cursor should be BACK", GREEN)
        self.wait(2)
        self.ask("5b. Cursor came back", back)

        name = "6. Rescue key, app closed"
        self.state.app_pid, self.state.deadline_ms = 0, 1  # the rescue sets this back to 0
        self.show(f"{name}\n\nNothing is hidden now. Press Ctrl+Alt+Shift+C again")
        if self.dry:
            subprocess.run(rescue_command(), check=True)
        self.record(name, self.wait(15, shown))
        self.state.deadline_ms = 0

        name = "7. A program with its own cursor"
        self.root.config(cursor="pencil")
        self.show("This window now uses its own pencil cursor.\n\nPoint at it")
        self.wait(0.5 if self.dry else 3)
        self.hide(name, 2000)
        self.wait(4, shown)
        self.show("The pencil should be BACK", GREEN)
        self.wait(2)
        self.ask(name, "Did the PENCIL vanish on red and come back on green?")
        self.root.config(cursor="")
        self.stop_app()

        failed = [n for n, passed in self.results if not passed]
        self.show("All done. Everything passed." if not failed else "Done. Failed:\n" + "\n".join(failed),
                  RED if failed else GREEN)
        self.wait(1 if self.dry else 5)
        return 1 if failed else 0


def suspend(pid: int) -> None:
    """Freeze a process, as if it had stopped responding."""
    import ctypes
    from ctypes import wintypes

    handle = win32.kernel32.OpenProcess(0x0800, False, pid)  # PROCESS_SUSPEND_RESUME
    ctypes.windll.ntdll.NtSuspendProcess(wintypes.HANDLE(handle))
    win32.kernel32.CloseHandle(handle)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry", action="store_true")
    parser.add_argument("--fake-app", type=int, metavar="LIMIT_MS")
    options = parser.parse_args()
    if options.fake_app:
        fake_app(options.fake_app, options.dry)
        sys.exit()
    if not claim_single_instance():
        sys.exit("Cursor Teleport is running. Quit it from the tray first.")
    drill = Drill(options.dry)
    try:
        sys.exit(drill.run())
    finally:
        drill.stop_app()
        cursor_hide.show()
