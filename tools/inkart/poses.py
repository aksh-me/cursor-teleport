"""The animation: what the ink does in every frame.

Positions are written as (along, across) the direction of travel, in "units" where the
arrow is 12 x 20, so one description works for all four edges. `along` = 0 is the
monitor's edge. Gravity, light and the arrow itself never turn with the direction.
"""
import numpy as np

from . import render, shapes
from .shapes import X, Y

EXIT_FRAMES, ENTRY_FRAMES = 18, 20
STREAM_UNITS = 30  # how far the joined stream reaches, before it's stretched to fit
OUTWARD = {"right": (1, 0), "left": (-1, 0), "bottom": (0, 1), "top": (0, -1)}
BODY = np.array([4.5, 9.5])  # middle of the arrow, measured from its tip
DOWN = np.array([0.0, 1.0])


def ramp(f, *keys):
    """Smooth value at frame f through (frame, value) keys."""
    frames, values = zip(*keys)
    if f <= frames[0]:
        return float(values[0])
    for (f0, v0), (f1, v1) in zip(keys, keys[1:]):
        if f <= f1:
            t = (f - f0) / (f1 - f0)
            return float(v0 + (v1 - v0) * t * t * (3 - 2 * t))
    return float(values[-1])


class Space:
    """Turns (along, across) units into logical px on the canvas."""

    def __init__(self, travel, centre, size):
        self.travel = np.asarray(travel, float)
        self.side = np.abs(self.travel[::-1])  # always points right or down
        self.centre, self.size = np.asarray(centre, float), float(size)

    def at(self, along, across):
        return self.centre + self.size * (along * self.travel + across * self.side)

    def along(self):
        """How far along every pixel is, in units."""
        return self._measure(self.travel)

    def across(self):
        return self._measure(self.side)

    def _measure(self, axis):
        (ax, ay), (cx, cy) = axis.tolist(), self.centre.tolist()
        return ((X - cx) * ax + (Y - cy) * ay) / self.size

    def blob(self, along, across, r_along, r_across):
        radii = self.size * np.maximum(np.abs(self.travel) * r_along + self.side * r_across, 0.05)
        return shapes.ellipse(self.at(along, across), *radii)

    def arm(self, start, bend, end, r0, r1, bulb):
        """A tendril that narrows and ends in a round bulb. Points are (along, across)."""
        points = shapes.curve(*(self.at(*p) for p in (start, bend, end)))
        radii = np.append(np.linspace(r0, r1, len(points) - 2), [(r1 + bulb) / 2, bulb])
        return shapes.stroke(points, self.size * radii)


# angle (0 = straight away from the edge, 90 = down or right along it), length, thickness, delay
ARMS = [(-80, 17, 1.5, 0.0), (-55, 14, 1.2, 0.8), (-27, 17, 1.4, 0.3), (2, 13, 1.1, 1.1),
        (27, 18, 1.4, 0.2), (54, 13, 1.2, 0.9), (79, 18, 1.6, 0.4)]


def _arms(space, field, f, peak, gone, direction, join, reach=1.0, root=0.0):
    """Tendrils shooting out of the edge, swaying and pulling back in."""
    for angle, length, thick, delay in ARMS:
        grow = ramp(f, (peak - 4 + delay, 0), (peak + delay, 1), (gone - 3, 0.75), (gone + delay, 0))
        if grow <= 0.02:
            continue
        a = np.radians(angle + 6 * np.sin(f * 0.5 + angle))
        tip = np.array([direction * np.cos(a), np.sin(a)]) * length * reach * grow
        bend = tip * 0.55 + np.array([0, 2.2 * np.sin(angle)])
        thin = 0.45 + 0.55 * grow
        field = shapes.smooth_union(field, space.arm(
            (root, np.sin(a) * 3), (bend[0] + root, bend[1]), (tip[0] + root, tip[1]),
            thick * 1.5 * thin, thick * 0.42 * thin, thick * 0.95 * thin), join * space.size)
    return field


def _drops(space, field, f, drops, drag=0.82):
    """Droplets: (launch frame, start, velocity, radius, frames to live)."""
    for launch, start, velocity, radius, life in drops:
        age = f - launch
        if not 0 <= age < life:
            continue
        slow = (1 - drag**age) / (1 - drag)
        fall = 0.035 * age * age
        centre = space.at(start[0] + velocity[0] * slow, start[1] + velocity[1] * slow) + DOWN * fall * space.size
        speed = (space.travel * velocity[0] + space.side * velocity[1]) * drag**age + DOWN * 0.07 * age
        size = radius * ramp(age, (0, 0.6), (2, 1), (life * 0.6, 0.9), (life, 0.0))
        stretch = min(np.hypot(*speed) * 1.6, 2.6)
        if size > 0.08:
            field = shapes.union(field, shapes.teardrop(centre, size * space.size, speed, stretch))
    return field


def _grain(space, f, density, seed, fade):
    """Screentone dots breaking loose, as if the ink turns to dust."""
    spacing = 2.3
    u, v = (X + Y) / spacing * 0.7071, (X - Y) / spacing * 0.7071
    rng = np.random.default_rng([seed, 99])
    table = rng.random((256, 256)).astype(np.float32)
    chance = table[np.floor(u).astype(int) % 256, np.floor(v).astype(int) % 256]
    distance = np.hypot(u % 1 - 0.5, v % 1 - 0.5) * spacing
    radius = np.clip(density - chance, 0, 0.5) * 2 * spacing * 0.46
    return _rimmed(distance - radius, (radius > 0.12) * fade, rim=0.45)


def _rimmed(field, fade, rim=0.8):
    """Solid black with a light rim, so it shows on dark screens too. Premultiplied."""
    core = np.clip(0.5 - field * 3, 0, 1)
    light = np.clip(0.5 - (field - rim) * 3, 0, 1) * render.HALO_ALPHA * (1 - core)
    return ((20 * core + 255 * light) * fade).astype(np.float32), ((core + light) * fade).astype(np.float32)


def _lines(strokes, fade):
    return _rimmed(np.minimum.reduce(strokes), fade)


def _flow(space, f, seed):
    """Slow waves in the surface, stretched along the direction of travel."""
    field = shapes.noise(seed, *(np.abs(space.travel) * 34 + space.side * 11), octaves=2)
    shift = np.rint(space.travel * f * 2.2 * shapes.DETAIL).astype(int)
    return np.roll(field, (shift[1], shift[0]), (0, 1)) * 2.4


def _exit(edge, f, liquid_scale):
    travel = np.array(OUTWARD[edge], float)
    tip = np.array([min(-12 * travel[0], 0), min(-20 * travel[1], 0)])
    contact = {"right": (0, 11), "left": (0, 8), "bottom": (6, 0), "top": (4, 0)}[edge]
    size = ramp(f, (1, 1), (6, liquid_scale))
    space = Space(travel, contact, size)
    along, across = space.along(), space.across()

    # The arrow, eaten away from the edge inwards while the rest is dragged along.
    front = ramp(f, (1.5, 2), (4, -2), (7, -8), (10, -21))
    wobble = shapes.noise(5, 9 * size, 9 * size, 2) * 2
    drag = ramp(f, (2, 0), (9, 5)) * travel * size
    arrow = shapes.arrow(space.centre + (tip - contact) * size + drag, size)
    soften = ramp(f, (2.5, 0), (6, 1)) * size
    if soften > 0:  # the straight sides go wavy and round off as it melts
        arrow = arrow + shapes.noise(8, 6.5 * size, 6.5 * size, 1) * 2.6 * soften - 0.5 * soften
    body = np.maximum(arrow, (along - front - wobble) * size * 0.8) if f > 1.5 else arrow

    mass = ramp(f, (2, 0), (4.5, 3.2), (8, 5.6), (11, 3.6), (14.5, 0))
    if mass > 0.1:
        liquid = space.blob(-mass * 0.42, 0, mass, ramp(f, (2, 2), (5, 4.5), (8, 6.5), (12, 4.5), (14.5, 1)))
        pool = space.blob(0.4, 0, mass * 0.45, mass * 1.7)
        liquid = shapes.smooth_union(liquid, pool, 4 * size)
        liquid = _arms(space, liquid, f, 7, 14, -1, 2.6, root=-mass * 0.3)
        # Heavy drips off the bottom.
        for x, length, start in ((-4.5, 12, 2), (-8, 9, 3)):
            hang = length * ramp(f, (start, 0), (start + 5, 1), (11, 0.8), (13.5, 0))
            if hang > 0.3:
                top = space.at(x * min(mass / 5, 1), 0)
                points = [top, top + DOWN * hang * 0.6 * size, top + DOWN * (hang + 3) * size]
                liquid = shapes.smooth_union(
                    liquid, shapes.stroke(points, size * np.array([2.2, 0.8, 1.3])), 3 * size)
        # The last long tail being pulled into the edge.
        tail = ramp(f, (8, 0), (10.5, 24), (12.5, 20), (15, 0))
        if tail > 0.5:
            liquid = shapes.smooth_union(liquid, space.arm(
                (0, 0), (-tail * 0.5, 2.4), (-tail, -1.5), 2.4, 0.7, 1.35), 4 * size)
        body = shapes.smooth_union(body, liquid, 2.6 * size)

    grain_amount = ramp(f, (8, 0), (12, 1), (14, 0.9), (17, 0.1))
    if grain_amount > 0.02:  # the edge side crumbles
        body = body + ramp(f, (10, 0), (14.5, 5)) * size * np.exp(-((along / 3) ** 2))
    body = _drops(space, body, f, [
        (5, (-5, -8), (-0.9, -2.2), 1.2, 10), (6, (-9, -4), (-2.1, -0.9), 1.5, 10),
        (6.5, (-8, 4), (-2.4, 0.5), 1.1, 9), (7, (-5, 9), (-1.2, 1.9), 1.6, 10),
        (7.5, (-3, -10), (-0.5, -1.7), 0.9, 9), (8, (-12, -1), (-1.7, -0.3), 1.2, 9.5),
        (9, (-3, 10), (-0.6, 1.3), 1.0, 8), (10, (-14, 0), (-1.1, -0.2), 0.9, 7.8),
        (10.5, (-7, -6), (-1.0, -0.8), 0.8, 7.2)])

    wet = np.clip((along - front - wobble + 4) / 5, 0, 1) if f > 1.5 else 0.0
    drawing = render.ink(body, liquid=wet, flow=_flow(space, f, 11), roundness=3.4 * size,
                         line=ramp(f, (2, 1.2), (6, 1.5), (14, 1.1)))

    back = render.blank()
    if f < 5:  # ripples and small curls where the arrow first touches
        strength = ramp(f, (0, 0.55), (2, 1), (5, 0))
        rings = [np.abs(np.hypot(along * 1.7, across) - r * (1 + f * 0.22)) * size - 0.35
                 for r in (2.6, 4.4)]
        curls = [space.arm((0, c), (-2.5, c * 1.2), (-3.2 - f * 0.4, c * (1.5 + f * 0.1)), 0.5, 0.2, 0.45)
                 for c in (-4.5, 4.2)]
        back = _lines(rings + curls, strength)
    if grain_amount > 0.02:
        spread = np.exp(-((along / 5.5) ** 2) - (across / (9 + f * 0.35)) ** 2)
        back = render.over(_grain(space, f, spread * 1.15 * grain_amount, 21, ramp(f, (14, 1), (17.5, 0))), back)
    if f > 12:
        fade = ramp(f, (12, 0), (14, 1), (17.8, 0))
        marks = []
        for a, c, turn in ((-5, -10, 1), (-7.5, -5, 0.6), (-7, 6, -0.7), (-4.5, 11, -1)):
            move = 1 + (f - 12) * 0.06
            marks.append(space.arm((a * move, c * move), (a * move - 1.6, c * move + turn * 1.2),
                                   (a * move - 1.2, c * move + turn * 3.4), 0.1, 0.28, 0.08))
        back = render.over(_lines(marks, fade), back)
    return {"splash": back, "cursor": drawing}


def _entry_splash(edge, f, liquid_scale, flying):
    space = Space(-np.array(OUTWARD[edge], float), (0, 0), liquid_scale)
    along, across = space.along(), space.across()
    swell = (ramp(f, (-1, 0.35), (3, 1), (9, 0.9), (13, 0.5), (16.5, 0)) if flying
             else ramp(f, (-1, 0.35), (3, 1), (9, 0.55), (13, 0.4), (16.5, 0)))
    body = np.full(X.shape, 1e3, np.float32)
    if swell > 0.02:
        body = space.blob(-0.5, 0, 4.2 * swell, 11 * swell)
        body = _arms(space, body, f + 2.2, 5, 11, 1, 2.6, reach=0.8)
    if flying and 3 < f < 11:  # a stream shoots out, snaps, and springs back
        out = ramp(f, (3, 4), (5.2, 15), (10.5, 0))
        body = shapes.smooth_union(body, space.arm(
            (0, 0), (out * 0.5, -1), (out, 0), 4.5, ramp(f, (4, 2.4), (8, 0.8)), 1.7), 4 * space.size)
    body = _drops(space, body, f, [
        (0, (2, -5), (2.6, -2.4), 1.7, 12), (0, (3, 3), (3.3, 0.9), 1.2, 11),
        (0.5, (2, 6), (2.5, 2.4), 1.8, 12), (0.5, (2, -8), (1.4, -2.6), 1.0, 10),
        (1, (3, -2), (3.6, -0.7), 1.0, 10), (1.5, (2, 9), (1.3, 2.2), 1.2, 11),
        (2, (3, 1), (2.8, 1.6), 0.8, 11), (9, (6, -3), (0.8, -0.7), 0.9, 10),
        (10, (9, 3), (0.7, 0.5), 1.0, 9.6), (11, (5, 2), (0.5, 0.2), 0.8, 8.8)])
    drawing = render.ink(body, flow=_flow(space, f, 12), roundness=3.4 * space.size, line=1.4)
    amount = ramp(f, (9, 0), (13, 0.8), (18.5, 0))
    if amount > 0.02:
        spread = np.exp(-((along / 5) ** 2) - (across / 9) ** 2)
        drawing = render.over(drawing, _grain(space, f, spread * amount, 22, ramp(f, (14, 1), (18, 0))))
    return drawing


def _stream(edge, f, liquid_scale):
    """The band of ink between the edge and the arrow. The app stretches it to fit."""
    if not 4 <= f < 16:
        return render.blank()
    space = Space(-np.array(OUTWARD[edge], float), (0, 0), liquid_scale)
    end, thick = STREAM_UNITS, ramp(f, (4, 1), (8, 0.95), (12, 0.5), (14, 0.34))
    gap = ramp(f, (12.2, 0), (15.8, 0.5))  # where it snaps, both halves pull back
    parts = [(0, 1)] if gap <= 0 else [(0, 0.5 - gap), (0.5 + gap, 1)]
    body = np.full(X.shape, 1e3, np.float32)
    for start, stop in parts:
        t = np.linspace(start, stop, 14)
        points = [space.at(end * a, 1.1 * np.sin(a * 5 + f * 0.45)) for a in t]
        radii = thick * np.interp(t, [0, 0.25, 0.6, 1], [6.5, 4.0, 2.9, 3.4])
        if gap > 0:  # pinch the torn ends
            radii = radii * np.clip(np.abs(t - 0.5) - gap + 0.12, 0.1, 0.5) * 2
        body = shapes.smooth_union(body, shapes.stroke(points, radii * space.size), 3 * space.size)
    web = ramp(f, (6.5, 0), (9, 1), (10.5, 0.8), (13.4, 0))
    if web > 0.05:  # side strands leave holes between them, like stretched gum
        for c, to, bow in ((-11, 0.62, -5.5), (10.5, 0.7, 6.5), (6.5, 0.4, 5.0)):
            body = shapes.smooth_union(body, space.arm(
                (-1, c), (end * to * 0.45, bow), (end * to, np.sign(c) * 1.0),
                1.9 * web, 0.75 * web, 1.0 * web), 2.2 * space.size)
    grey, alpha = render.ink(body, flow=_flow(space, f, 13), roundness=3.0 * space.size,
                             line=ramp(f, (10, 1.4), (14, 0.8)))
    # Grows out of the splash without a line, until the splash is small enough to cover.
    rise = np.clip((space.along() + ramp(f, (6, -0.5), (9, 4))) / 3.5, 0, 1)
    return grey * rise, alpha * rise


def attach(edge, f, liquid_scale):
    """Where the stream meets the arrow, in logical px from the arrow's anchor."""
    size = _arrow_size(f, liquid_scale)
    return BODY * size * _settle(f) + np.array(OUTWARD[edge], float) * 3 * size


def _arrow_size(f, liquid_scale):
    return ramp(f, (9, liquid_scale), (16, 1))


def _settle(f):
    """0 while the blob is centred on its path, 1 once the arrow's tip is."""
    return ramp(f, (4, 0), (11, 1))


def _entry_cursor(edge, f, liquid_scale, flying):
    if f < 4:
        return render.blank()
    size = _arrow_size(f, liquid_scale)
    travel = -np.array(OUTWARD[edge], float)
    space = Space(travel, BODY * size * _settle(f), size)
    clean = shapes.arrow(space.centre - BODY * size, size)
    if f >= 16:
        return render.ink(clean, liquid=0.0, line=1.2)

    head = shapes.polygon([space.at(*p) for p in (
        (7, 0), (-1.5, -7), (-1.5, -3), (-7, -2.6), (-7, 2.6), (-1.5, 3), (-1.5, 7))]) - 1.3 * size
    form = ramp(f, (6.5, 0), (9.2, 1))
    body = head * (1 - form) + clean * form
    thick = ramp(f, (4, 1), (8, 0.95), (12, 0.5), (14, 0.34))
    trail = ramp(f, (4, 1), (10, 1), (15, 0))
    edge_fade = 1.0
    if trail > 0.03:
        if flying:
            tail = space.arm((-3, 0), (-9 * trail, 1.2), (-17 * trail, -0.6), 3.4 * thick, 0.8 * trail, 0.5 * trail)
            body = shapes.smooth_union(body, tail, 4 * size)
        else:
            tail = shapes.stroke([space.at(0, 0), space.at(-9 * trail - 2, 0)],
                                 size * np.array([3.4, 3.4]) * thick)
            body = shapes.smooth_union(body, tail, 3 * size)
            if f < 12.2:  # melt into the stream underneath, so no line shows between them
                edge_fade = np.clip((space.along() + 6.5) / 2.5, 0, 1).astype(np.float32)
    if flying:
        body = _drops(space, body, f, [
            (5, (-12, -2), (-1.6, -0.7), 1.3, 8), (6, (-13, 2), (-1.8, 0.6), 1.0, 8),
            (7.5, (-14, 0), (-1.5, -0.1), 1.1, 7.5)])
    front = ramp(f, (7, 12), (10, -1), (15, -12))
    wet = np.clip((front - space.along()) / 5, 0, 1).astype(np.float32)
    drawing = render.ink(body, liquid=wet, flow=_flow(space, f, 14), roundness=3.2 * size, line=1.4 - 0.2 * form)
    drawing = drawing[0] * edge_fade, drawing[1] * edge_fade
    dust = ramp(f, (10, 0), (12.5, 0.5), (15.8, 0))
    if dust > 0.02:  # a few specks shaken off the new arrow
        spread = np.exp(-(((space.along() - 5) / 7) ** 2) - (space.across() / 9) ** 2)
        drawing = render.over(drawing, _grain(space, f, spread * dust, 23, 1.0))
    return drawing


def _speed_lines(edge, f):
    fade = ramp(f, (0, 0.85), (2, 1), (4, 0.7), (6.5, 0))
    out = np.zeros((shapes.CANVAS * shapes.SCALE,) * 2 + (4,), np.uint8)
    if fade <= 0.01:
        return out
    size = out.shape[0]
    axis = (np.arange(size, dtype=np.float32) + 0.5) / shapes.SCALE - shapes.CANVAS / 2
    x, y = np.meshgrid(axis, axis)
    inward = -np.array(OUTWARD[edge], float)
    middle = np.arctan2(inward[1], inward[0])
    radius, angle = np.hypot(x, y), np.arctan2(y, x)
    grey, alpha = np.zeros_like(x), np.zeros_like(x)
    rng = np.random.default_rng(31)
    for k in range(34):
        a = middle + np.radians(-86 + 172 * (k + rng.uniform(-0.35, 0.35)) / 33)
        start, stop = rng.uniform(62, 105) + f * 5, rng.uniform(150, 182)
        off = (angle - a + np.pi) % (2 * np.pi) - np.pi
        width = rng.uniform(0.35, 1.0) * np.clip((radius - start) / 60, 0, 1)  # thin end first
        strength = np.clip((radius - start) / 12, 0, 1) * np.clip((stop - radius) / 25, 0, 1)
        line = _rimmed(np.abs(off) * radius - width, strength * fade * 0.9, rim=0.7)
        grey, alpha = render.over(line, (grey, alpha))
    out[..., 3] = np.rint(alpha * 255)
    out[..., :3] = np.rint(np.where(alpha > 1 / 512, grey / np.maximum(alpha, 1e-6), 0))[..., None]
    out[out[..., 3] == 0] = 0
    return out


def frame(kind, edge, version, index, liquid_scale):
    """Every layer of one frame, as 896 x 896 RGBA images."""
    if kind == "exit":
        return {name: render.finish(d) for name, d in _exit(edge, index, liquid_scale).items()}
    flying = version == "flying"
    layers = {
        "splash": render.finish(_entry_splash(edge, index, liquid_scale, flying)),
        "cursor": render.finish(_entry_cursor(edge, index, liquid_scale, flying)),
        "speedlines": _speed_lines(edge, index),
    }
    if not flying:
        layers["stream"] = render.finish(_stream(edge, index, liquid_scale))
    return layers
