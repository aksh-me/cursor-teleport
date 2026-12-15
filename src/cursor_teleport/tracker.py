"""Turns a stream of cursor positions into "the cursor just changed monitor" events."""
from collections import deque
from dataclasses import dataclass
from math import dist

from .screens import Crossing, Monitor, Point, find_crossing, monitor_at

SPEED_WINDOW_MS = 50


@dataclass(frozen=True)
class Event:
    crossing: Crossing
    speed: float  # logical px per second


class Tracker:
    def __init__(self, monitors: list[Monitor]):
        self.reset(monitors)

    def reset(self, monitors: list[Monitor]) -> None:
        self._monitors = monitors
        self._history = deque(maxlen=16)  # (time, position, monitor), about 130 ms

    def sample(self, t_ms: float, pos: Point) -> Event | None:
        last = self._history[-1][2] if self._history else None
        if last and last.rect.contains(*pos):  # the usual case, kept cheap
            self._history.append((t_ms, pos, last))
            return None
        monitor = monitor_at(self._monitors, *pos)
        if monitor is None:  # can happen for a moment while monitors change
            return None
        previous = self._history[-1][1] if last else None
        self._history.append((t_ms, pos, monitor))
        if last is None:
            return None
        return Event(find_crossing(last, monitor, previous, pos), self._speed())

    def _speed(self) -> float:
        samples = list(self._history)
        now = samples[-1][0]
        recent = [s for s in samples if now - s[0] <= SPEED_WINDOW_MS]
        if len(recent) < 2:
            recent = samples[-2:]
        length = sum(dist(a[1], b[1]) / a[2].scale for a, b in zip(recent, recent[1:]))
        return length / max(now - recent[0][0], 1) * 1000
