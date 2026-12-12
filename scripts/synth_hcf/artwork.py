"""Deterministic procedural artwork. It stands in for poster and backdrop art only;
it is not a rendering of any real title."""
from __future__ import annotations

import colorsys

import numpy as np
from PIL import Image, ImageDraw

from .rng import SeededRng

RGB = tuple[int, int, int]


def _hsv(h: float, s: float, v: float) -> RGB:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return round(r * 255), round(g * 255), round(b * 255)


def palette(rng: SeededRng, bright: bool) -> list[RGB]:
    hue = rng.unit()
    if bright:
        return [_hsv(hue + rng.uniform(-0.05, 0.05), rng.uniform(0.0, 0.12), rng.uniform(0.9, 1.0)) for _ in range(4)]
    return [_hsv(hue + rng.uniform(-0.18, 0.18), rng.uniform(0.35, 0.85), rng.uniform(0.25, 0.85)) for _ in range(4)]


def render_artwork(width: int, height: int, rng: SeededRng, bright: bool = False) -> Image.Image:
    colors = palette(rng, bright)
    angle = rng.uniform(0.0, np.pi)
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float32)
    t = (xs / max(1, width - 1)) * np.cos(angle) + (ys / max(1, height - 1)) * np.sin(angle)
    t = (t - t.min()) / max(1e-6, float(t.max() - t.min()))
    start, end = np.array(colors[0], np.float32), np.array(colors[1], np.float32)
    pixels = start[None, None, :] * (1.0 - t[..., None]) + end[None, None, :] * t[..., None]
    art = Image.fromarray(np.clip(np.rint(pixels), 0, 255).astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(art)
    for index in range(rng.integer(2, 5)):
        color = colors[2 + index % 2]
        cx, cy = rng.uniform(0, width), rng.uniform(0, height)
        radius = rng.uniform(0.12, 0.45) * min(width, height)
        box = [cx - radius, cy - radius * rng.uniform(0.5, 1.5), cx + radius, cy + radius * rng.uniform(0.5, 1.5)]
        if rng.chance(0.5):
            draw.ellipse(box, fill=color)
        else:
            draw.rectangle(box, fill=color)
    return art
