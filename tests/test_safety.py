import subprocess
import sys
import threading
import time

import pytest

from cursor_teleport import safety
from cursor_teleport.safety import CursorGuard


class FakeBackend:
    def __init__(self, state):
        self.log, self.state = [], state
        self.hide_works = self.show_works = True

    def hide(self):
        self.log.append("hide")
        self.deadline_at_hide = self.state.deadline_ms
        return self.hide_works

    def show(self):
        self.log.append("show")
        return self.show_works


class FakeGuardian:
    alive = True

    def poll(self):
        return None if self.alive else 1


@pytest.fixture
def backend(state):
    return FakeBackend(state)


@pytest.fixture
def started():
    return []


@pytest.fixture
def guard(state, backend, started):
    def start_guardian(pid):
        started.append(FakeGuardian())
        return started[-1]

    g = CursorGuard(state, backend, start_guardian)
    yield g
    g.show("test over")


def test_constructor_shows_the_cursor_unconditionally(guard, backend):
    assert backend.log == ["show"]


def test_hide_tells_guardian_before_hiding(guard, backend):
    assert guard.hide(1000)
    assert backend.deadline_at_hide > 0
    assert guard.hidden


def test_show_clears_the_deadline(guard, backend, state):
    guard.hide(1000)
    guard.show("test")
    assert backend.log[-1] == "show"
    assert state.deadline_ms == 0
    assert not guard.hidden


def test_watchdog_shows_after_limit(guard, backend):
    guard.hide(100)
    time.sleep(0.3)
    assert backend.log[-1] == "show"
    assert not guard.hidden


def test_watchdog_ignores_an_older_hide(guard):
    guard.hide(100)
    guard.show("test")
    guard.hide(1000)
    time.sleep(0.3)
    assert guard.hidden


def test_error_inside_hiding_still_shows(guard, backend):
    with pytest.raises(ValueError):
        with guard.hiding(600) as hidden:
            assert hidden
            raise ValueError
    assert backend.log[-1] == "show"


def test_hide_refused_while_guardian_is_dead(guard, backend, started):
    started[0].alive = False
    assert guard.hide(600) is False
    assert "hide" not in backend.log
    assert len(started) == 2
    assert guard.hide(600) is True


def test_failed_backend_hide_clears_deadline(guard, backend, state):
    backend.hide_works = False
    assert guard.hide(600) is False
    assert state.deadline_ms == 0
    assert not guard.hidden


def test_process_ends_itself_if_the_cursor_cannot_be_shown(guard, backend, monkeypatch):
    exits = []
    monkeypatch.setattr(safety.os, "_exit", exits.append)
    guard.hide(1000)
    backend.show_works = False
    guard.show("test")
    backend.show_works = True
    assert exits == [3]


def test_failed_show_while_nothing_is_hidden_keeps_the_app(guard, backend, monkeypatch):
    """At startup, Windows shows the cursor for us anyway if the app ends, so just log it."""
    exits = []
    monkeypatch.setattr(safety.os, "_exit", exits.append)
    backend.show_works = False
    guard.show("startup")
    backend.show_works = True
    assert exits == []


def test_refused_hide_still_shows_in_case_it_half_worked(guard, backend):
    backend.hide_works = False
    backend.log.clear()
    guard.hide(600)
    assert backend.log == ["hide", "show"]


def test_hooks_show_the_cursor_on_errors(guard, backend, monkeypatch):
    for module, name in ((sys, "excepthook"), (threading, "excepthook")):
        monkeypatch.setattr(module, name, lambda *a: None)
    monkeypatch.setattr(safety.atexit, "register", lambda *a: None)
    safety.install_hooks(guard)

    guard.hide(1000)
    sys.excepthook(ValueError, ValueError(), None)
    assert not guard.hidden

    guard.hide(1000)
    t = threading.Thread(target=lambda: 1 / 0)
    t.start()
    t.join()
    assert not guard.hidden


def test_second_instance_is_refused():
    code = (
        "from cursor_teleport.safety import claim_single_instance as c;"
        "print(c('CursorTeleportTest-mutex'), flush=True); input()"
    )
    first = subprocess.Popen(
        [sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    assert first.stdout.readline().strip() == "True"
    assert safety.claim_single_instance("CursorTeleportTest-mutex") is False
    first.communicate("\n")
