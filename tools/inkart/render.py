"""Turns distance fields into ink: outline, glossy grey body, screentone and highlights."""
import cv2
import numpy as np

from .shapes import CANVAS, DETAIL, SCALE, X, Y

LIGHT = np.array([-0.52, -0.62, 0.59], np.float32)  # from the top left, towards the viewer
HALO_WIDTH, HALO_ALPHA = 1.0, 0.6
DOT_SPACING = 3.2


def _smoothstep(a, b, v):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _distances(sdf):
    """True distances in logical px, inside and outside the shape."""
    inside = (sdf < 0).astype(np.uint8)
    return [cv2.distanceTransform(m, cv2.DIST_L2, 5) / DETAIL for m in (inside, 1 - inside)]


def _blur(image, sigma):
    return cv2.GaussianBlur(image, (0, 0), sigma * DETAIL)


def _normals(d_in, roundness):
    """Pretend the flat shape is puffed up like a drop, and find which way it faces."""
    t = np.clip(d_in / roundness, 0, 1)
    height = _blur(np.sqrt(1 - (1 - t) ** 2) * roundness, 0.5)
    gy, gx = np.gradient(height, 1 / DETAIL)
    length = np.sqrt(gx * gx + gy * gy + 1)
    return -gx / length, -gy / length, 1 / length


def ink(sdf, liquid=1.0, flow=None, line=1.3, roundness=7.0, fade=1.0):
    """Draw one shape. Returns premultiplied (grey, alpha) at working size.

    liquid: 0 = clean white like the cursor, 1 = glossy liquid. May vary over the image.
    flow: a streaky noise field that bends the light so the surface looks like it's moving.
    """
    d_in, d_out = _distances(sdf)
    nx, ny, nz = _normals(d_in, roundness)
    if flow is not None:
        gy, gx = np.gradient(_blur(flow, 0.4), 1 / DETAIL)
        nx, ny = nx - gx * 1.5, ny - gy * 1.5
        length = np.sqrt(nx * nx + ny * ny + nz * nz)
        nx, ny, nz = nx / length, ny / length, nz / length
    light = nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]

    # Screentone: 45-degree dots that grow as the surface turns away from the light.
    shade = 1 - _smoothstep(0.05, 0.62, light)
    u, v = (X + Y) / DOT_SPACING * np.pi * 0.7071 * 2, (X - Y) / DOT_SPACING * np.pi * 0.7071 * 2
    dots = (np.cos(u) + np.cos(v)) / 4 + 0.5
    tone = _smoothstep(-0.12, 0.12, shade * 1.1 - dots)
    grey = 238 - 70 * shade - 62 * tone * shade
    # Highlights: a hard white streak with a thin dark lower lip, as in inked chrome.
    half = LIGHT + np.array([0, 0, 1], np.float32)
    half /= np.linalg.norm(half)
    gloss = nx * half[0] + ny * half[1] + nz * half[2]
    grey += (255 - grey) * _smoothstep(0.955, 0.975, gloss)
    grey = 255 + (grey - 255) * liquid

    # The outline gets heavier on the side away from the light.
    away = np.clip(-(nx * LIGHT[0] + ny * LIGHT[1]), 0, 1)
    width = line * (1 + 0.8 * _blur(away.astype(np.float32), 0.8) * liquid)
    outline = 1 - _smoothstep(-0.12, 0.12, d_in - width)
    grey = grey * (1 - outline) + 16 * outline

    body = (sdf < 0).astype(np.float32)
    halo = (d_out < HALO_WIDTH) * HALO_ALPHA * (1 - body)
    alpha = (body + halo) * fade
    return (grey * body + 255 * (1 - body)) * alpha, alpha


def blank():
    return np.zeros(X.shape, np.float32), np.zeros(X.shape, np.float32)


def over(top, bottom):
    """Put one drawing on top of another."""
    return top[0] + bottom[0] * (1 - top[1]), top[1] + bottom[1] * (1 - top[1])


def finish(drawing):
    """Shrink to output size, centre on the canvas and turn into straight-alpha RGBA."""
    grey, alpha = (cv2.resize(a, None, fx=SCALE / DETAIL, fy=SCALE / DETAIL, interpolation=cv2.INTER_AREA)
                   for a in drawing)
    grey = np.where(alpha > 1 / 512, grey / np.maximum(alpha, 1e-6), 0)
    size = CANVAS * SCALE
    out = np.zeros((size, size, 4), np.uint8)
    pad = (size - alpha.shape[0]) // 2
    small = out[pad : size - pad, pad : size - pad]
    small[..., :3] = np.clip(np.rint(grey), 0, 255)[..., None]
    small[..., 3] = np.clip(np.rint(alpha * 255), 0, 255)
    return out
