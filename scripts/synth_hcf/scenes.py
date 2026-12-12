"""Layout families. Each family builds a ``Scene``: controls with resting geometry,
the two focus targets of the A -> B transition, a distractor neighbour and the cue
style each profile uses.

Register a new family in ``FAMILIES``; nothing else needs to change.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Optional

from PIL import ImageFont

from .cues import cue_style, unit_px
from .geometry import Rect, visible_fraction
from .rng import SeededRng

POSITIONS = ("leading", "middle", "edge_clipped")
PROFILES = ("high_contrast", "standard")
EDGE_VISIBLE_FRACTION = 0.6
CUE_CLEARANCE_MARGIN_PX = 2
PLATTER_ASPECT_RANGE = (1.5, 4.0)
BASE_SHORT_SIDE_1080 = {"poster_shelf": 214, "button_row": 84, "settings_list": 86, "plain_buttons": 70}


@dataclass(frozen=True)
class Theme:
    name: str
    background_top: tuple[int, int, int]
    background_bottom: tuple[int, int, int]
    control_fill: tuple[int, int, int]
    text: tuple[int, int, int]
    secondary_text: tuple[int, int, int]


THEMES = {
    "dark": Theme("dark", (28, 30, 38), (10, 11, 15), (58, 58, 64), (236, 236, 240), (170, 170, 178)),
    "light": Theme("light", (238, 238, 242), (214, 214, 220), (250, 250, 252), (28, 28, 32), (96, 96, 104)),
}


@dataclass(frozen=True)
class SceneSpec:
    family: str
    seed: int
    position: str = "leading"
    control_scale: float = 1.0
    width: int = 1920
    height: int = 1080
    theme: str = "dark"
    supersample: int = 2

    def __post_init__(self) -> None:
        if self.family not in FAMILIES:
            raise ValueError(f"unknown family {self.family!r}; known: {sorted(FAMILIES)}")
        if self.position not in POSITIONS:
            raise ValueError(f"unknown position {self.position!r}; known: {POSITIONS}")
        if (self.width, self.height) not in ((1920, 1080), (3840, 2160)):
            raise ValueError("width x height must be 1920 x 1080 or 3840 x 2160")
        if self.theme not in THEMES:
            raise ValueError(f"unknown theme {self.theme!r}")
        if not 0.04 <= self.control_scale <= 2.0:
            raise ValueError("control_scale must be within [0.04, 2.0]")
        if self.supersample not in (1, 2, 4):
            raise ValueError("supersample must be 1, 2 or 4")

    @property
    def unit(self) -> float:
        return self.height / 1080

    @property
    def capture_scale(self) -> int:
        return 1 if self.height == 1080 else 2

    @property
    def scene_id(self) -> str:
        scale = f"{self.control_scale:.4f}".rstrip("0").rstrip(".").replace(".", "p")
        return f"{self.family}.{self.position}.s{scale}.{self.theme}.{self.height}p.seed{self.seed}"

    @property
    def split_group(self) -> str:
        """Artwork derives from (family, seed), so every position and profile that
        shares them shares one group."""
        return f"synth-hcf/{self.family}/seed{self.seed}"


@dataclass(frozen=True)
class Control:
    id: str
    element_type: str
    kind: str
    body: Rect
    text: Optional[str] = None
    text_size_px: float = 0.0
    corner_radius_px: int = 0
    focusable: bool = False
    traits: tuple[str, ...] = ()
    art_key: Optional[str] = None
    text_anchor: Optional[tuple[float, float]] = None
    accessibility_label: Optional[str] = None


@dataclass(frozen=True)
class Scene:
    spec: SceneSpec
    controls: tuple[Control, ...]
    target_a: str
    target_b: str
    distractor_target: str
    distractor_style: str
    cue_by_profile: dict[str, str] = field(default_factory=dict)

    def control(self, control_id: str) -> Control:
        for control in self.controls:
            if control.id == control_id:
                return control
        raise KeyError(control_id)


def font(size_px: float) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=max(6, round(size_px)))


def label(control_id: str, text: str, size_px: float, anchor_x: float, anchor_y: float, supersample: int) -> Control:
    return Control(control_id, "label", "label", text_rect(text, size_px, anchor_x, anchor_y, supersample), text,
                   size_px, text_anchor=(anchor_x, anchor_y))


def text_rect(text: str, size_px: float, anchor_x: float, anchor_y: float, supersample: int) -> Rect:
    """Pixel box of left-middle anchored text, measured at the render supersample."""
    left, top, right, bottom = font(size_px * supersample).getbbox(text, anchor="lm")
    s = supersample
    x0 = int((anchor_x * s + left) // s)
    y0 = int((anchor_y * s + top) // s)
    x1 = -int(-(anchor_x * s + right) // s)
    y1 = -int(-(anchor_y * s + bottom) // s)
    return Rect(x0, y0, x1 - x0, y1 - y0)


def text_width(text: str, size_px: float, supersample: int) -> int:
    left, _, right, _ = font(size_px * supersample).getbbox(text, anchor="lm")
    return -int(-(right - left) // supersample)


def _strip(spec: SceneSpec, sizes: list[int], gap: int, start: float, along_limit: int, anchor_index: int,
           position: str) -> tuple[list[int], int, int, int]:
    """Lay out a 1-D strip and choose A, B and the distractor neighbour C.

    For ``edge_clipped`` the strip shifts so item A shows EDGE_VISIBLE_FRACTION of its
    extent at the far edge; B and C are its preceding neighbours.
    """
    offsets = [0]
    for size in sizes[:-1]:
        offsets.append(offsets[-1] + size + gap)
    if position == "leading":
        a, b, c = 0, 1, 2
        origin = start
    elif position == "middle":
        a, b, c = anchor_index, anchor_index + 1, anchor_index - 1
        origin = start
    else:
        a = anchor_index + 1
        b, c = a - 1, a - 2
        origin = along_limit - round(EDGE_VISIBLE_FRACTION * sizes[a]) - offsets[a]
    return [round(origin + o) for o in offsets], a, b, c


def _keep(rect: Rect, spec: SceneSpec) -> bool:
    return visible_fraction(rect, spec.width, spec.height) > 0.0


def _cue_reach(spec: SceneSpec, cue_by_profile: dict[str, str], resting_extent: float) -> int:
    """Pixels the widest of the scene's cues reaches past a resting control of
    ``resting_extent`` along one axis. Ring insets stay at display size while controls
    scale, so gaps and caption offsets must keep at least this clearance, or the cue
    would paint over a neighbour that is annotated as unoccluded."""
    reach = 0
    for name in cue_by_profile.values():
        style = cue_style(name)
        inset = unit_px(style.outer_inset_px, spec.height) if style.outline != "none" else 0
        reach = max(reach, inset + math.ceil((style.growth - 1) * resting_extent / 2))
    return reach + CUE_CLEARANCE_MARGIN_PX


def _poster_shelf(spec: SceneSpec, rng: SeededRng) -> Scene:
    u, s = spec.unit, spec.control_scale
    cues = {"high_contrast": "moat", "standard": "standard_lift"}
    w, h = round(380 * u * s), round(214 * u * s)
    gap = max(round(48 * u * s), _cue_reach(spec, cues, w))
    caption_clearance = _cue_reach(spec, cues, h)
    count = max(6, int(spec.width / (w + gap)) + 3)
    xs, a, b, c = _strip(spec, [w] * count, gap, 80 * u, spec.width, 2, spec.position)
    top = round(400 * u)
    caption_size = 26 * u * s
    controls = [label("header", "Up Next", 44 * u, 80 * u, top - 70 * u, spec.supersample)]
    for index, x in enumerate(xs):
        body = Rect(x, top, w, h)
        if not _keep(body, spec):
            continue
        title = f"Title {index + 1:02d}"
        controls.append(Control(f"card{index:02d}", "collectionItem", "card", body, None, 0,
                                round(12 * u * s), True, ("button",), f"card{index:02d}",
                                accessibility_label=title))
        caption_y = top + h + 28 * u * s
        caption_y += max(0, top + h + caption_clearance - text_rect(title, caption_size, x, caption_y,
                                                                     spec.supersample).y)
        caption = label(f"caption{index:02d}", title, caption_size, x, caption_y, spec.supersample)
        if _keep(caption.body, spec):
            controls.append(caption)
    return Scene(spec, tuple(controls), f"card{a:02d}", f"card{b:02d}", f"card{c:02d}",
                 rng.pick(("authored_border", "bright_artwork")), cues)


def _button_row(spec: SceneSpec, rng: SeededRng) -> Scene:
    u, s = spec.unit, spec.control_scale
    labels = ["Play", "Trailer", "Up Next", "Episodes", "More", "Cast", "Related", "Extras"]
    size = 30 * u * s
    cues = {"high_contrast": "ring", "standard": "standard_fill"}
    widths = [max(round(200 * u * s), text_width(t, size, spec.supersample) + round(72 * u * s)) for t in labels]
    h = round(84 * u * s)
    gap = max(round(36 * u * s), _cue_reach(spec, cues, max(widths)))
    xs, a, b, c = _strip(spec, widths, gap, 80 * u, spec.width, 2, spec.position)
    backdrop = Rect(0, 0, spec.width, round(0.6 * spec.height))
    controls = [Control("backdrop", "imageView", "image", backdrop, art_key="backdrop"),
                label("title", "Feature Presentation", 64 * u, 80 * u, 690 * u, spec.supersample)]
    top = round(820 * u)
    for index, (x, width) in enumerate(zip(xs, widths)):
        body = Rect(x, top, width, h)
        if _keep(body, spec):
            controls.append(Control(f"button{index:02d}", "primaryButton", "button", body, labels[index], size,
                                    round(12 * u * s), True, ("button",)))
    return Scene(spec, tuple(controls), f"button{a:02d}", f"button{b:02d}", f"button{c:02d}",
                 "authored_border", cues)


def _settings_list(spec: SceneSpec, rng: SeededRng) -> Scene:
    u, s = spec.unit, spec.control_scale
    labels = ["General", "Accounts", "Video and Audio", "Screen Saver", "AirPlay and HomeKit",
              "Remotes and Devices", "Apps", "Accessibility", "Network", "Privacy and Security",
              "System", "Developer"]
    cues = {"high_contrast": "filled_row", "standard": "standard_fill"}
    h = round(86 * u * s)
    gap = max(round(12 * u * s), _cue_reach(spec, cues, h))
    ys, a, b, c = _strip(spec, [h] * len(labels), gap, 180 * u, spec.height, 3, spec.position)
    x, w = round(860 * u), spec.width - round(860 * u) - round(80 * u)
    controls = [Control("icon", "imageView", "image", Rect(round(160 * u), round(300 * u), round(520 * u),
                                                            round(520 * u)), art_key="icon")]
    for index, y in enumerate(ys):
        body = Rect(x, y, w, h)
        if _keep(body, spec):
            controls.append(Control(f"row{index:02d}", "listRow", "row", body, labels[index], 32 * u * s,
                                    round(10 * u * s), True, ("button",)))
    return Scene(spec, tuple(controls), f"row{a:02d}", f"row{b:02d}", f"row{c:02d}",
                 "selected_fill", cues)


def _plain_buttons(spec: SceneSpec, rng: SeededRng) -> Scene:
    u, s = spec.unit, spec.control_scale
    labels = ["Home", "Movies", "TV Shows", "Sports", "Kids", "Search", "Library", "Settings", "Store", "Live"]
    cues = {"high_contrast": "platter", "standard": "standard_fill"}
    size = 30 * u * s
    h = round(70 * u * s)
    widths = [max(text_width(t, size, spec.supersample) + round(24 * u * s),
                  round(rng.uniform(*PLATTER_ASPECT_RANGE) * h)) for t in labels]
    gap = max(round(24 * u * s), _cue_reach(spec, cues, max(widths)))
    total = sum(widths) + gap * (len(widths) - 1)
    start = max(80 * u, (spec.width - total) / 2) if spec.position != "middle" else 80 * u
    xs, a, b, c = _strip(spec, widths, gap, start, spec.width, 3, spec.position)
    top = round(60 * u)
    controls = []
    for index, (x, width) in enumerate(zip(xs, widths)):
        body = Rect(x, top, width, h)
        if _keep(body, spec):
            controls.append(Control(f"tab{index:02d}", "primaryButton", "plain", body, labels[index], size,
                                    round(h / 2), True, ("button",)))
    poster_w, poster_h = round(300 * u), round(450 * u)
    for index in range(5):
        body = Rect(round(80 * u) + index * (poster_w + round(48 * u)), round(420 * u), poster_w, poster_h)
        if _keep(body, spec):
            controls.append(Control(f"poster{index:02d}", "imageView", "image", body, art_key=f"poster{index:02d}"))
    return Scene(spec, tuple(controls), f"tab{a:02d}", f"tab{b:02d}", f"tab{c:02d}",
                 "selected_fill", cues)


FAMILIES: dict[str, Callable[[SceneSpec, SeededRng], Scene]] = {
    "poster_shelf": _poster_shelf,
    "button_row": _button_row,
    "settings_list": _settings_list,
    "plain_buttons": _plain_buttons,
}


def control_scale_for_encoded_side(family: str, encoded_short_side: float, width: int = 1920,
                                   height: int = 1080) -> float:
    """Control scale whose focus target measures ``encoded_short_side`` pixels after
    the 640 x 640 letterbox (HCF337 asks for 3, 6, 12 and 24)."""
    delivered = encoded_short_side * max(width, height) / 640
    return round(delivered / (BASE_SHORT_SIDE_1080[family] * height / 1080), 4)


def build_scene(spec: SceneSpec) -> Scene:
    scene = FAMILIES[spec.family](spec, SeededRng("scene", spec.family, spec.seed, spec.position))
    ids = {control.id for control in scene.controls}
    for role, control_id in (("A", scene.target_a), ("B", scene.target_b), ("distractor", scene.distractor_target)):
        if control_id not in ids:
            raise ValueError(f"{spec.scene_id}: {role} target {control_id} is off-screen")
        if not scene.control(control_id).focusable:
            raise ValueError(f"{spec.scene_id}: {role} target {control_id} is not focusable")
    if len(ids) != len(scene.controls):
        raise ValueError(f"{spec.scene_id}: duplicate control ids")
    return scene
