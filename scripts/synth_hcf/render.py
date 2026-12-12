"""Rasterize a scene for one frame variant. Drawing happens at ``supersample`` times
the output size and is box-reduced, so edges anti-alias while integer geometry stays
exact."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .artwork import render_artwork
from .cues import (FOCUS_WHITE, MOAT_DARK, SHADOW_BLUR_PX, SHADOW_OFFSET_PX, CueGeometry, CueStyle,
                   DistractorStyle, cue_geometry, unit_px)
from .geometry import Rect
from .rng import SeededRng
from .scenes import THEMES, Control, Scene, font


@dataclass(frozen=True)
class FrameRequest:
    profile: str
    focused_id: Optional[str]
    cue: Optional[CueStyle]
    distractor_id: Optional[str] = None
    distractor: Optional[DistractorStyle] = None


@dataclass(frozen=True)
class RenderedFrame:
    image: Image.Image
    cue: Optional[CueGeometry]
    bodies: dict[str, Rect]
    selected_ids: frozenset[str]


class _Canvas:
    def __init__(self, width: int, height: int, supersample: int) -> None:
        self.s = supersample
        self.height = height
        self.image = Image.new("RGB", (width * supersample, height * supersample))
        self.draw = ImageDraw.Draw(self.image)

    def px(self, value_1080: float) -> int:
        return unit_px(value_1080, self.height)

    def gradient(self, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> None:
        h = self.image.height
        t = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
        rows = np.array(top, np.float32) * (1.0 - t) + np.array(bottom, np.float32) * t
        pixels = np.broadcast_to(np.clip(np.rint(rows), 0, 255).astype(np.uint8), (h, self.image.width, 3))
        self.image.paste(Image.fromarray(np.ascontiguousarray(pixels), "RGB"))

    def rounded(self, rect: Rect, radius: int, fill=None, outline=None, width: int = 0) -> None:
        self.draw.rounded_rectangle(rect.corners(self.s), radius=max(0, radius * self.s), fill=fill,
                                    outline=outline, width=width * self.s)

    def paste_art(self, rect: Rect, radius: int, art: Image.Image) -> None:
        mask = Image.new("L", art.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, art.width - 1, art.height - 1], radius=max(0, radius * self.s),
                                               fill=255)
        self.image.paste(art, (rect.x * self.s, rect.y * self.s), mask)

    def shadow(self, body: Rect, radius: int) -> None:
        blur, offset = self.px(SHADOW_BLUR_PX), self.px(SHADOW_OFFSET_PX)
        reach = 3 * blur + offset
        area = body.expanded(reach)
        mask = Image.new("L", (area.width * self.s, area.height * self.s), 0)
        local = Rect(reach, reach + offset, body.width, body.height)
        ImageDraw.Draw(mask).rounded_rectangle(local.corners(self.s), radius=radius * self.s, fill=160)
        mask = mask.filter(ImageFilter.GaussianBlur(blur * self.s))
        self.image.paste((0, 0, 0), (area.x * self.s, area.y * self.s), mask)

    def text(self, text: str, size_px: float, x: float, y: float, color, anchor: str) -> None:
        self.draw.text((x * self.s, y * self.s), text, fill=color, font=font(size_px * self.s), anchor=anchor)

    def reduced(self) -> Image.Image:
        return self.image.reduce(self.s) if self.s > 1 else self.image


def _art(scene: Scene, control: Control, rect: Rect, supersample: int, bright: bool) -> Image.Image:
    rng = SeededRng("art", scene.spec.family, scene.spec.seed, control.art_key or control.id, bright)
    return render_artwork(rect.width * supersample, rect.height * supersample, rng, bright=bright)


def render_frame(scene: Scene, request: FrameRequest) -> RenderedFrame:
    spec = scene.spec
    theme = THEMES[spec.theme]
    canvas = _Canvas(spec.width, spec.height, spec.supersample)
    canvas.gradient(theme.background_top, theme.background_bottom)
    bodies: dict[str, Rect] = {}
    selected: set[str] = set()
    geometry: Optional[CueGeometry] = None

    ordered = sorted(scene.controls, key=lambda c: c.id == request.focused_id)
    for control in ordered:
        focused = control.id == request.focused_id
        distractor = request.distractor if control.id == request.distractor_id else None
        cue = request.cue if focused else None
        body = control.body
        if cue is not None:
            geometry = cue_geometry(cue, control.body, spec.height)
            body = geometry.body
            radius = control.corner_radius_px
            if cue.shadow:
                canvas.shadow(body, radius)
            if cue.outline != "none":
                outer_radius = radius + body.x - geometry.outer.x if radius else 0
                if cue.outline == "moat":
                    canvas.rounded(geometry.outer, outer_radius, fill=FOCUS_WHITE)
                    inner = geometry.outer.expanded(-geometry.stroke_px)
                    canvas.rounded(inner, radius + body.x - inner.x if radius else 0, fill=MOAT_DARK)
                else:
                    canvas.rounded(geometry.outer, outer_radius, outline=FOCUS_WHITE, width=geometry.stroke_px)
        if distractor is not None and distractor.marks_selected:
            selected.add(control.id)
        bodies[control.id] = body
        _draw_body(canvas, scene, control, body, theme, cue, distractor)
    return RenderedFrame(canvas.reduced(), geometry, bodies, frozenset(selected))


def _draw_body(canvas: _Canvas, scene: Scene, control: Control, body: Rect, theme, cue: Optional[CueStyle],
               distractor: Optional[DistractorStyle]) -> None:
    s = scene.spec.supersample
    radius = control.corner_radius_px
    fill = cue.body_fill if cue and cue.body_fill else (distractor.fill if distractor and distractor.fill else None)
    text_color = cue.text_color if cue and cue.text_color else theme.text
    if control.kind in ("card", "image"):
        bright = bool(distractor and distractor.bright_artwork)
        canvas.paste_art(body, radius, _art(scene, control, body, s, bright))
    elif control.kind == "button":
        canvas.rounded(body, radius, fill=fill or theme.control_fill)
    elif control.kind == "row":
        canvas.rounded(body, radius, fill=fill or _row_rest(theme))
    elif control.kind == "plain" and fill:
        canvas.rounded(body, radius, fill=fill)
    if distractor is not None and distractor.border_px:
        canvas.rounded(body, radius, outline=FOCUS_WHITE, width=canvas.px(distractor.border_px))
    if control.text is None:
        return
    if control.kind == "label":
        canvas.text(control.text, control.text_size_px, *control.text_anchor, theme.secondary_text, "lm")
    elif control.kind == "row":
        size = control.text_size_px * body.height / control.body.height
        canvas.text(control.text, size, body.x + canvas.px(28), body.y + body.height / 2, text_color, "lm")
    else:
        size = control.text_size_px * body.height / control.body.height
        color = text_color if (cue or control.kind == "button") else theme.secondary_text
        canvas.text(control.text, size, body.x + body.width / 2, body.y + body.height / 2, color, "mm")


def _row_rest(theme) -> tuple[int, int, int]:
    return tuple(round(0.85 * a + 0.15 * b) for a, b in zip(theme.background_top, theme.control_fill))
