"""When each frame shows and where the arrow is. Pure maths, shared with the art preview."""

ENTRY_START, CURSOR_BACK, END = 60, 300, 450  # ms after the crossing
EXIT_FRAMES, ENTRY_FRAMES = 18, 20
TAKEOVER = 17  # the first entry frame where the real cursor is visible again
TRAVEL_START = ENTRY_START + (CURSOR_BACK - ENTRY_START) * 4 / TAKEOVER  # pose 02 begins

Vector = tuple[float, float]


def exit_index(ms: float) -> int | None:
    return int(ms / CURSOR_BACK * EXIT_FRAMES) if 0 <= ms < CURSOR_BACK else None


def entry_index(ms: float) -> int | None:
    if ENTRY_START <= ms < CURSOR_BACK:
        return int((ms - ENTRY_START) / (CURSOR_BACK - ENTRY_START) * TAKEOVER)
    if CURSOR_BACK <= ms < END:
        return TAKEOVER + int((ms - CURSOR_BACK) / (END - CURSOR_BACK) * (ENTRY_FRAMES - TAKEOVER))
    return None


def arrow_anchor(ms: float, entry: Vector, live: Vector) -> Vector:
    """The arrow leaves the edge at pose 02 and settles on the live cursor at CURSOR_BACK."""
    t = min(max((ms - TRAVEL_START) / (CURSOR_BACK - TRAVEL_START), 0), 1)
    t = 1 - (1 - t) ** 2
    return entry[0] + (live[0] - entry[0]) * t, entry[1] + (live[1] - entry[1]) * t


def stream_stretch(edge: str, reach: float, end: Vector) -> tuple[float, float, float, float]:
    """The matrix (m11, m12, m21, m22) that makes the stream end at `end`.

    The stream is drawn straight out from the edge, `reach` long. Its root stays put on the
    edge while the rest slants and stretches. `end` is measured from the entry point.
    """
    sign = 1 if edge in ("left", "top") else -1
    x, y = end[0] / reach * sign, end[1] / reach * sign
    return (x, y, 0, 1) if edge in ("left", "right") else (1, 0, x, y)


def ink_zoom(kind: str, layer: str, index: int, effect_scale: float) -> float:
    """How much to enlarge a frame for the chosen effect size.

    The arrow must match the real cursor whenever it's a clean arrow, so its layer eases
    between real size and the chosen size as it melts and re-forms.
    """
    if layer != "cursor":
        return effect_scale
    t = (index - 1) / 5 if kind == "exit" else (16 - index) / 7
    t = min(max(t, 0), 1)
    return 1 + (effect_scale - 1) * t * t * (3 - 2 * t)
