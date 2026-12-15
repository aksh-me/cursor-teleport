"""Distance fields: each shape is an array that is negative inside and positive outside.

Coordinates are logical px, with (0, 0) at the anchor in the middle of the canvas.
"""
import cv2
import numpy as np

CANVAS = 448  # logical px
SCALE = 2  # output px per logical px
DETAIL = 4  # working px per logical px; reduced to SCALE at the end for smooth edges
REACH = 144  # ink is only worked out this far from the anchor, to save time

ARROW = np.array([(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)], np.float32)

_axis = (np.arange(2 * REACH * DETAIL, dtype=np.float32) + 0.5) / DETAIL - REACH
X, Y = np.meshgrid(_axis, _axis)


def polygon(points, x=X, y=Y):
    """Exact distance to a polygon (after Inigo Quilez)."""
    points = np.asarray(points, np.float32)
    best, sign = np.full(x.shape, np.inf, np.float32), np.ones(x.shape, np.float32)
    for (ax, ay), (bx, by) in zip(points, np.roll(points, 1, axis=0)):
        ex, ey, wx, wy = bx - ax, by - ay, x - ax, y - ay
        t = np.clip((wx * ex + wy * ey) / (ex * ex + ey * ey), 0, 1)
        best = np.minimum(best, (wx - ex * t) ** 2 + (wy - ey * t) ** 2)
        c = np.stack([y >= ay, y < by, ex * wy > ey * wx])
        sign[c.all(0) | (~c).all(0)] *= -1
    return sign * np.sqrt(best)


def arrow(tip=(0, 0), size=1.0, x=X, y=Y):
    return polygon(ARROW * size + np.asarray(tip, np.float32), x, y)


def ellipse(centre, rx, ry):
    """Close enough to a distance for blobs."""
    cx, cy, rx, ry = (float(v) for v in (*centre, rx, ry))  # plain floats keep arrays 32-bit
    k = np.hypot((X - cx) / rx, (Y - cy) / ry)
    return (k - 1) * min(rx, ry)


def stroke(points, radii):
    """A line through the points whose thickness changes along the way."""
    points, radii = np.asarray(points, float).tolist(), np.asarray(radii, float).tolist()
    best = np.full(X.shape, np.inf, np.float32)
    for (ax, ay), (bx, by), ra, rb in zip(points, points[1:], radii, radii[1:]):
        ex, ey = bx - ax, by - ay
        t = np.clip(((X - ax) * ex + (Y - ay) * ey) / max(ex * ex + ey * ey, 1e-6), 0, 1)
        best = np.minimum(best, np.hypot(X - ax - ex * t, Y - ay - ey * t) - ra - (rb - ra) * t)
    return best


def curve(p0, p1, p2, n=10):
    """Points on a smooth bend from p0 to p2, pulled towards p1."""
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2 = (np.asarray(p, np.float32) for p in (p0, p1, p2))
    return (1 - t) ** 2 * p0 + 2 * t * (1 - t) * p1 + t**2 * p2


def teardrop(centre, radius, velocity, stretch):
    """A drop with its tail pointing back along its path."""
    speed = np.hypot(*velocity)
    back = -np.asarray(velocity, np.float32) / max(speed, 1e-6)
    tail = np.asarray(centre, np.float32) + back * radius * (1 + stretch)
    return stroke([centre, tail], [radius, radius * 0.12])


def union(a, b):
    return np.minimum(a, b)


def smooth_union(a, b, k):
    """Join two shapes with a liquid-looking neck. k is how far the join reaches."""
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k / 4


def noise(seed, cell_x, cell_y, octaves=3):
    """Smooth random field, about -1..1. Cells are in logical px; unequal cells make streaks."""
    total, size = np.zeros(X.shape, np.float32), X.shape[0]
    for o in range(octaves):
        rng = np.random.default_rng([seed, o])
        nx, ny = (max(int(2 * REACH * 2**o / c) + 3, 4) for c in (cell_x, cell_y))
        grid = rng.uniform(-1, 1, (ny, nx)).astype(np.float32)
        total += cv2.resize(grid, (size, size), interpolation=cv2.INTER_CUBIC) * 0.5**o
    return total / 1.3
