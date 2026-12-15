import inspect
import subprocess
import sys

from conftest import after

from cursor_teleport import win32
from cursor_teleport.guardian import GRACE_MS, SharedState, run
from cursor_teleport.win32 import awake_ms, end_process, is_running


def test_shared_state_is_seen_through_a_second_handle():
    a, b = SharedState("CursorTeleportTest-shared"), SharedState("CursorTeleportTest-shared")
    assert (b.app_pid, b.deadline_ms) == (0, 0)
    a.app_pid, a.deadline_ms = 1234, 2**40
    assert (b.app_pid, b.deadline_ms) == (1234, 2**40)


def test_shows_cursor_when_app_dies(child, state, spy):
    after(0.2, end_process, child.real_pid)
    assert run(child.real_pid, state, show=spy) == "app_gone"
    assert spy.calls == 1


def test_shows_cursor_when_app_is_already_gone(child, state, spy):
    end_process(child.real_pid)
    assert run(child.real_pid, state, show=spy) == "app_gone"
    assert spy.calls == 1


def test_ends_a_frozen_app(child, state, spy):
    state.deadline_ms = awake_ms() - GRACE_MS - 1
    assert run(child.real_pid, state, show=spy) == "app_frozen"
    assert not is_running(child.real_pid)
    assert spy.calls == 1


def test_leaves_app_alone_within_grace(child, state, spy):
    state.deadline_ms = awake_ms() + 300
    after(0.5, setattr, state, "deadline_ms", 0)  # app showed the cursor 200 ms late
    after(1.2, end_process, child.real_pid)
    assert run(child.real_pid, state, show=spy) == "app_gone"


def test_sleep_does_not_count_towards_the_deadline():
    # A test can't put the PC to sleep, so pin the clock that stops during sleep.
    assert "QueryUnbiasedInterruptTime" in inspect.getsource(win32.awake_ms)


def test_guardian_process_starts_without_qt():
    r = subprocess.run(
        [sys.executable, "-X", "importtime", "-m", "cursor_teleport", "--guardian", "999999"],
        capture_output=True, text=True, timeout=20,
    )
    assert r.returncode == 0, r.stderr[-500:]
    assert "cursor_teleport.guardian" in r.stderr
    assert "PySide6" not in r.stderr
