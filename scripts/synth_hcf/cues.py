"""Focus cue and distractor styles.

Sizes are in 1080p pixels and scale with image height, matching the
resolution-normalized geometry in ``hcf_outer_ring670.py``. Every value here is an
authored approximation of native rendering; check it against real HCF frames.

Add a style by registering it in ``CUE_STYLES`` or ``DISTRACTOR_STYLES``; scenes
name styles, so no other module changes.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .geometry import Rect

RGB = tuple[int, int, int]

FOCUS_WHITE: RGB = (248, 248, 250)
MOAT_DARK: RGB = (12, 12, 16)
FOCUS_TEXT: RGB = (16, 16, 20)
SHADOW_BLUR_PX = 12
SHADOW_OFFSET_PX = 10
SHADOW_REACH_PX = 3 * SHADOW_BLUR_PX + SHADOW_OFFSET_PX + 2


@dataclass(frozen=True)
class CueStyle:
    name: str
    protocol_category: str
    outline: str = "none"
    stroke_px: float = 0.0
    outer_inset_px: float = 0.0
    body_fill: Optional[RGB] = None
    text_color: Optional[RGB] = None
    growth: float = 1.0
    shadow: bool = False

    def __post_init__(self) -> None:
        if self.outline not in ("none", "ring", "moat"):
            raise ValueError(f"unknown outline {self.outline!r}")
        if self.protocol_category not in ("ring", "filled_row", "standard"):
            raise ValueError(f"unknown protocol category {self.protocol_category!r}")
        if self.outline != "none" and not 0 < self.stroke_px <= self.outer_inset_px:
            raise ValueError("outline needs 0 < stroke_px <= outer_inset_px")


@dataclass(frozen=True)
class CueGeometry:
    """Measured cue pixels for one focused body, in output image coordinates."""
    style: str
    protocol_category: str
    body: Rect
    outer: Rect
    stroke_px: int
    moat_px: int
    gap_px: int
    shadow_extent: Rect

    def as_dict(self, image_width: int, image_height: int) -> dict:
        return {
            "style": self.style,
            "protocolCategory": self.protocol_category,
            "bodyPixels": self.body.as_dict(),
            "visibleBodyPixels": self.body.clipped(image_width, image_height).as_dict(),
            "cueOuterPixels": self.outer.as_dict(),
            "visibleCueOuterPixels": self.outer.clipped(image_width, image_height).as_dict(),
            "strokePx": self.stroke_px,
            "moatPx": self.moat_px,
            "gapPx": self.gap_px,
        }


@dataclass(frozen=True)
class DistractorStyle:
    name: str
    marks_selected: bool = False
    border_px: float = 0.0
    fill: Optional[RGB] = None
    bright_artwork: bool = False


CUE_STYLES: dict[str, CueStyle] = {
    "ring": CueStyle("ring", "ring", outline="ring", stroke_px=4, outer_inset_px=10),
    "moat": CueStyle("moat", "ring", outline="moat", stroke_px=4, outer_inset_px=0.0135 * 1080),
    "filled_row": CueStyle("filled_row", "filled_row", body_fill=FOCUS_WHITE, text_color=FOCUS_TEXT),
    "platter": CueStyle("platter", "filled_row", body_fill=(236, 236, 240), text_color=FOCUS_TEXT, growth=1.04),
    "standard_lift": CueStyle("standard_lift", "standard", growth=1.10, shadow=True),
    "standard_fill": CueStyle("standard_fill", "standard", body_fill=FOCUS_WHITE, text_color=FOCUS_TEXT,
                              growth=1.06, shadow=True),
}

DISTRACTOR_STYLES: dict[str, DistractorStyle] = {
    "authored_border": DistractorStyle("authored_border", border_px=4),
    "bright_artwork": DistractorStyle("bright_artwork", bright_artwork=True),
    "selected_fill": DistractorStyle("selected_fill", marks_selected=True, fill=(112, 112, 120)),
}


def unit_px(value_1080: float, image_height: int) -> int:
    return max(1, round(value_1080 * image_height / 1080))


def cue_geometry(style: CueStyle, resting_body: Rect, image_height: int) -> CueGeometry:
    body = resting_body.scaled_about_center(style.growth)
    stroke = unit_px(style.stroke_px, image_height) if style.outline != "none" else 0
    inset = unit_px(style.outer_inset_px, image_height) if style.outline != "none" else 0
    inner_space = max(0, inset - stroke)
    outer = body.expanded(inset)
    shadow = body.expanded(unit_px(SHADOW_REACH_PX, image_height)) if style.shadow else outer
    return CueGeometry(
        style=style.name,
        protocol_category=style.protocol_category,
        body=body,
        outer=outer,
        stroke_px=stroke,
        moat_px=inner_space if style.outline == "moat" else 0,
        gap_px=inner_space if style.outline == "ring" else 0,
        shadow_extent=shadow,
    )


def cue_style(name: str) -> CueStyle:
    try:
        return CUE_STYLES[name]
    except KeyError as exc:
        raise ValueError(f"unknown cue style {name!r}; known: {sorted(CUE_STYLES)}") from exc


def distractor_style(name: str) -> DistractorStyle:
    try:
        return DISTRACTOR_STYLES[name]
    except KeyError as exc:
        raise ValueError(f"unknown distractor style {name!r}; known: {sorted(DISTRACTOR_STYLES)}") from exc
