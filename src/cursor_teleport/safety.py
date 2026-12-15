"""CursorGuard is the only way the app may hide the cursor."""
import atexit
import ctypes
import logging
import os
import sys
import threading
from contextlib import contextmanager

from . import cursor_hide, guardian, win32

log = logging.getLogger(__name__)
_ERROR_ALREADY_EXISTS = 183
_mutex = None


class CursorGuard:
    """Hides the cursor for a limited time and always brings it back."""

    def __init__(self, state, backend=cursor_hide, start_guardian=guardian.start):
        self._state = state
        self._backend = backend
        self._start_guardian = start_guardian
        self._lock = threading.RLock()
        self._hide_number = 0  # lets an old watchdog see that it's out of date
        self.hidden = False
        state.app_pid = os.getpid()
        self.show("startup")
        self._guardian = start_guardian(os.getpid())

    def hide(self, limit_ms: int) -> bool:
        """Hide the cursor for at most limit_ms. False means it's still visible."""
        with self._lock:
            if self._guardian.poll() is not None:
                log.warning("guardian was gone, restarting it; not hiding this time")
                self._guardian = self._start_guardian(os.getpid())
                return False
            self._state.deadline_ms = win32.awake_ms() + limit_ms
            if not self._backend.hide():
                self._state.deadline_ms = 0
                self._backend.show()  # in case it half worked: nobody can check (SPEC 6.1)
                log.error("Windows refused to hide the cursor")
                return False
            self.hidden = True
            self._hide_number += 1
            # A thread, not a Qt timer: it must work even if Qt's loop is stuck.
            watchdog = threading.Timer(limit_ms / 1000, self._watchdog, [self._hide_number])
            watchdog.daemon = True
            watchdog.start()
            log.info("cursor hidden, limit %d ms", limit_ms)
            return True

    def show(self, reason: str) -> None:
        with self._lock:
            if not self._backend.show():
                if self.hidden or self._state.deadline_ms:
                    log.critical("could not show the cursor (%s), ending the app", reason)
                    os._exit(3)  # Windows shows the cursor when this process ends
                log.error("could not show the cursor (%s), but this app hadn't hidden it", reason)
            self._state.deadline_ms = 0
            self.hidden = False
            log.info("cursor shown: %s", reason)

    @contextmanager
    def hiding(self, limit_ms: int):
        hidden = self.hide(limit_ms)
        try:
            yield hidden
        finally:
            self.show("finished")

    def _watchdog(self, hide_number: int) -> None:
        with self._lock:
            if self.hidden and hide_number == self._hide_number:
                log.warning("watchdog fired")
                self.show("watchdog")


def install_hooks(guard: CursorGuard) -> None:
    """Show the cursor on normal exit and on any uncaught error."""
    atexit.register(guard.show, "exit")
    old_hook, old_thread_hook = sys.excepthook, threading.excepthook

    def hook(*args):
        guard.show("error")
        log.error("uncaught error", exc_info=args)
        old_hook(*args)

    def thread_hook(args):
        guard.show("error in thread")
        log.error("uncaught error in thread", exc_info=args[:3])
        old_thread_hook(args)

    sys.excepthook, threading.excepthook = hook, thread_hook


def claim_single_instance(name: str = "CursorTeleport") -> bool:
    """True if this is the only running copy. Windows frees the claim on exit."""
    global _mutex
    _mutex = win32.kernel32.CreateMutexW(None, False, f"Local\\{name}-running")
    return ctypes.get_last_error() != _ERROR_ALREADY_EXISTS
