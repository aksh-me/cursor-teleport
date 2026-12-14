import subprocess
import sys
import threading
import uuid

import pytest

from cursor_teleport import win32


class Spy:
    """Stands in for cursor_hide.show, so tests never touch the real cursor."""

    def __init__(self):
        self.calls = 0

    def __call__(self):
        self.calls += 1
        return True


@pytest.fixture
def spy():
    return Spy()


@pytest.fixture
def state():
    from cursor_teleport.guardian import SharedState

    return SharedState(f"CursorTeleportTest-{uuid.uuid4()}")


@pytest.fixture
def child():
    """A harmless process standing in for the app.

    real_pid is the pid it prints: a venv's python.exe is only a launcher.
    """
    p = subprocess.Popen(
        [sys.executable, "-c", "import os, time; print(os.getpid(), flush=True); time.sleep(60)"],
        stdout=subprocess.PIPE,
        text=True,
    )
    p.real_pid = int(p.stdout.readline())
    yield p
    win32.end_process(p.real_pid)
    p.wait(5)
    p.stdout.close()


def after(seconds, action, *args):
    t = threading.Timer(seconds, action, args)
    t.daemon = True
    t.start()
