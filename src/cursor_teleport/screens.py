"""Monitor rectangles and the maths of crossing between them. No Windows or Qt calls.

Everything is in real pixels. A rectangle's right and bottom are just outside it,
so two monitors side by side share the same number for their common edge.
"""
from dataclasses import dataclass
from itertools import permutations

Point = tuple[int, int]


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom


@dataclass(frozen=True)
class Monitor:
    name: str
    rect: Rect
    scale: float  # 1.25 means Windows scaling is set to 125%


@dataclass(frozen=True)
class Crossing:
    src: Monitor
    dst: Monitor
    exit_edge: str
    exit_point: Point
    entry_edge: str
    entry_point: Point


def monitor_at(monitors: list[Monitor], x: int, y: int) -> Monitor | None:
    return next((m for m in monitors if m.rect.contains(x, y)), None)


def _facing(a: Rect, b: Rect) -> list[tuple[str, str]]:
    """Edge pairs (a's edge, b's edge) that face each other. Two pairs if b is diagonal to a."""
    pairs = []
    if b.left >= a.right:
        pairs.append(("right", "left"))
    elif b.right <= a.left:
        pairs.append(("left", "right"))
    if b.top >= a.bottom:
        pairs.append(("bottom", "top"))
    elif b.bottom <= a.top:
        pairs.append(("top", "bottom"))
    return pairs


def facing_edges(monitors: list[Monitor]) -> set[tuple[Monitor, str, Monitor, str]]:
    """Every (source, exit edge, destination, entry edge) that could happen."""
    return {
        (a, out, b, into)
        for a, b in permutations(monitors, 2)
        for out, into in _facing(a.rect, b.rect)
    }


def find_crossing(src: Monitor, dst: Monitor, p0: Point, p1: Point) -> Crossing:
    """Where the straight line from p0 (on src) to p1 (on dst) leaves one and enters the other."""

    def progress(rect: Rect, edge: str) -> float:
        """How far along the line the edge is: 0 at p0, 1 at p1."""
        axis = 0 if edge in ("left", "right") else 1
        return (getattr(rect, edge) - p0[axis]) / (p1[axis] - p0[axis])

    def point_on(rect: Rect, edge: str) -> Point:
        t = progress(rect, edge)
        x = round(p0[0] + t * (p1[0] - p0[0]))
        y = round(p0[1] + t * (p1[1] - p0[1]))
        # Windows can jump the cursor past a gap, so keep the point on its own monitor.
        if edge in ("left", "right"):
            return getattr(rect, edge), min(max(y, rect.top), rect.bottom - 1)
        return min(max(x, rect.left), rect.right - 1), getattr(rect, edge)

    out, into = min(_facing(src.rect, dst.rect), key=lambda pair: progress(src.rect, pair[0]))
    return Crossing(src, dst, out, point_on(src.rect, out), into, point_on(dst.rect, into))
