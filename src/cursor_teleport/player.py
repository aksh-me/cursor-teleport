"""Plays one crossing: ink on the old monitor, then the arrow re-forming on the new one."""
import logging
import time
from math import dist
from typing import NamedTuple

from .overlay import SpriteWindow
from .screens import Monitor
from .timeline import (CURSOR_BACK, END, arrow_anchor, entry_index, exit_index, stream_stretch)
from .tracker import Event

log = logging.getLogger(__name__)
CHOICE_FRAME = 4  # pose 02: the arrow leaves the edge, joined to it or flying
JOINED_LIMIT = 1.5  # how far beyond its drawn length the stream may start out
CLICK_FADE_MS = 80


class Windows(NamedTuple):
    """The two windows of one monitor."""

    edge: SpriteWindow  # splash, stream and speed lines, fixed to the crossing point
    arrow: SpriteWindow  # the blob or arrow, following the cursor


class Player:
    def __init__(self, guard, store, windows: dict[Monitor, Windows],
                 clock=lambda: time.perf_counter() * 1000):
        self._guard, self._store, self._windows, self._clock = guard, store, windows, clock
        self.playing = False
        self.slow = 1  # 4 = slow motion
        self.speed_lines = True

    def start(self, event: Event, target=None) -> None:
        """Hide the cursor and begin. target replaces the live cursor when testing from the tray."""
        if self.playing:
            self.cancel("crossed again")
        if not self._guard.hide(round(max(600, END * self.slow * 1.5))):
            return
        self._crossing, self._target = event.crossing, target
        self._version = None  # joined or flying, not known yet
        self._clicked_at = None
        self._cursor_back = False
        self._started = self._clock()
        self.playing = True

    def tick(self, live, button_down: bool) -> None:
        if not self.playing:
            return
        try:
            self._draw((self._clock() - self._started) / self.slow, self._target or live, button_down)
        except BaseException:
            self.cancel("error in the effect")
            raise

    def cancel(self, reason: str) -> None:
        if self.playing:
            self.playing = False
            self._guard.show(reason)
            self._hide_windows()

    def _draw(self, ms, live, button_down) -> None:
        if ms >= END:
            self.playing = False
            if not self._cursor_back:
                self._guard.show("effect finished")
            self._hide_windows()
            return
        arrow_due = not self._cursor_back  # kept for one more tick, so nothing blinks
        if button_down and self._clicked_at is None and not self._cursor_back:
            self._clicked_at = ms
            self._show_cursor("clicked")
        elif ms >= CURSOR_BACK and not self._cursor_back:
            self._show_cursor("arrow is complete")
        self._draw_exit(ms)
        self._draw_entry(ms, live, arrow_due)

    def _show_cursor(self, reason) -> None:
        self._cursor_back = True
        self._guard.show(reason)

    def _draw_exit(self, ms) -> None:
        c = self._crossing
        window, index = self._windows[c.src].edge, exit_index(ms)
        if index is None:
            window.hide()
            return
        window.place(c.exit_point, self._canvas(c.src, self._store.canvas))
        sprites = [self._store.get("exit", c.exit_edge, layer, "joined", index, c.src)
                   for layer in ("splash", "cursor")]
        window.draw([(s, None) for s in sprites if s])

    def _draw_entry(self, ms, live, arrow_due) -> None:
        c, index = self._crossing, entry_index(ms)
        if index is None:
            return
        zoom = self._store.logical(c.dst)
        if self._version is None and index >= CHOICE_FRAME:
            near = dist(live, c.entry_point) <= JOINED_LIMIT * self._store.joined_reach * zoom
            self._version = "joined" if near else "flying"
        version = self._version or "joined"  # the first frames are the same in both

        fade = 1.0
        if self._clicked_at is not None:
            fade = max(0.0, 1 - (ms - self._clicked_at) / CLICK_FADE_MS)
            arrow_due = fade > 0

        def sprite(layer):
            return self._store.get("entry", c.entry_edge, layer, version, index, c.dst)

        tip = arrow_anchor(ms, c.entry_point, live)
        layers = [(sprite("speedlines"), None)] if self.speed_lines else []
        layers.append((sprite("splash"), None))
        if version == "joined" and arrow_due:
            ax, ay = self._store.attach(c.entry_edge, index)
            end = tip[0] - c.entry_point[0] + ax * zoom, tip[1] - c.entry_point[1] + ay * zoom
            reach = self._store.joined_reach * zoom
            layers.append((sprite("stream"), stream_stretch(c.entry_edge, reach, end)))
        windows = self._windows[c.dst]
        windows.edge.place(c.entry_point, self._canvas(c.dst, self._store.canvas))
        windows.edge.draw([layer for layer in layers if layer[0]])

        arrow = sprite("cursor")
        if arrow and arrow_due:
            windows.arrow.place((round(tip[0]), round(tip[1])),
                                self._canvas(c.dst, self._store.arrow_canvas))
            windows.arrow.draw([(arrow, None)], fade)
        else:
            windows.arrow.hide()

    def _canvas(self, monitor, logical) -> float:
        """The window multiplies by the monitor's scale, so only add the cursor size here."""
        return logical * self._store.logical(monitor) / monitor.scale

    def _hide_windows(self) -> None:
        for pair in self._windows.values():
            pair.edge.hide()
            pair.arrow.hide()
