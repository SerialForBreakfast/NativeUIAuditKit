"""Generate matched frame variants for every scene and write images, v1.3
annotations, cue sidecars and a run manifest."""
from __future__ import annotations

import io
import json
import platform
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Optional

import numpy as np
import PIL
from PIL import features

from .cues import cue_style, distractor_style
from .records import annotation, cue_sidecar, sha256_bytes
from .render import FrameRequest, render_frame
from .scenes import FAMILIES, POSITIONS, Scene, SceneSpec, build_scene, control_scale_for_encoded_side

GENERATOR_VERSION = "synth-hcf-generator-1.1.0"
RUN_CONTRACT = "synth-hcf-run-v1"


@dataclass(frozen=True)
class Variant:
    name: str
    profile: str
    focus: Optional[str]
    distractor: bool = False


VARIANTS: dict[str, Variant] = {v.name: v for v in (
    Variant("hcf_focus_a", "high_contrast", "A"),
    Variant("hcf_focus_b", "high_contrast", "B"),
    Variant("std_focus_a", "standard", "A"),
    Variant("std_focus_b", "standard", "B"),
    Variant("hcf_no_focus", "high_contrast", None),
    Variant("hcf_no_focus_distractor", "high_contrast", None, distractor=True),
    Variant("hcf_focus_a_distractor", "high_contrast", "A", distractor=True),
)}

# (kind, first, second, role of the element the pair is about). A pair is emitted only
# when both variants were generated.
PAIR_RULES: tuple[tuple[str, str, str, str], ...] = (
    ("profile_counterpart", "hcf_focus_a", "std_focus_a", "A"),
    ("profile_counterpart", "hcf_focus_b", "std_focus_b", "B"),
    ("focus_transition", "hcf_focus_a", "hcf_focus_b", "A"),
    ("focus_transition", "std_focus_a", "std_focus_b", "A"),
    ("matched_negative", "hcf_focus_a", "hcf_no_focus", "A"),
    ("distractor_negative", "hcf_no_focus", "hcf_no_focus_distractor", "distractor"),
    ("distractor_negative", "hcf_focus_a", "hcf_focus_a_distractor", "distractor"),
)


@dataclass(frozen=True)
class GenerationConfig:
    families: tuple[str, ...] = tuple(FAMILIES)
    positions: tuple[str, ...] = POSITIONS
    seeds: tuple[int, ...] = (0, 1)
    themes: tuple[str, ...] = ("dark",)
    resolution: int = 1080
    control_scales: tuple[float, ...] = (1.0,)
    encoded_short_sides: tuple[float, ...] = ()
    variants: tuple[str, ...] = tuple(VARIANTS)
    supersample: int = 2

    def __post_init__(self) -> None:
        unknown = set(self.variants) - set(VARIANTS)
        if unknown:
            raise ValueError(f"unknown variants {sorted(unknown)}; known: {sorted(VARIANTS)}")
        if self.resolution not in (1080, 2160):
            raise ValueError("resolution must be 1080 or 2160")
        if self.control_scales and self.encoded_short_sides:
            raise ValueError("give control_scales or encoded_short_sides, not both")

    def scene_specs(self) -> list[SceneSpec]:
        width, height = (1920, 1080) if self.resolution == 1080 else (3840, 2160)
        specs = []
        for family in self.families:
            scales = ([control_scale_for_encoded_side(family, side, width, height) for side in self.encoded_short_sides]
                      or list(self.control_scales))
            for position in self.positions:
                for scale in scales:
                    for theme in self.themes:
                        for seed in self.seeds:
                            specs.append(SceneSpec(family, seed, position, scale, width, height, theme,
                                                   self.supersample))
        return specs


PRESETS: dict[str, GenerationConfig] = {
    # 4 families x 3 positions = 12 transitions, x 2 seeds x 2 profiles = 48 profile pairs (TTR SYNTH-HCF pilot shape).
    "pilot": GenerationConfig(),
    "small_targets": GenerationConfig(families=("poster_shelf", "button_row"), positions=("leading",), seeds=(0,),
                                      control_scales=(), encoded_short_sides=(24, 12, 6, 3),
                                      variants=("hcf_focus_a", "hcf_no_focus", "std_focus_a")),
    # Committed under synth_hcf/fixtures/v1: one ring-category and one filled-row-category scene.
    "fixture": GenerationConfig(families=("poster_shelf", "settings_list"), positions=("leading",), seeds=(0,),
                                variants=("hcf_focus_a", "std_focus_a", "hcf_no_focus")),
}


def environment() -> dict:
    return {"python": platform.python_version(), "pillow": PIL.__version__, "numpy": np.__version__,
            "zlib": features.version("zlib"), "freetype2": features.version("freetype2")}


def _png_bytes(image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=False, compress_level=9)
    return buffer.getvalue()


def _json_bytes(record: dict) -> bytes:
    return (json.dumps(record, indent=2, sort_keys=False) + "\n").encode("utf-8")


def frame_request(scene: Scene, variant: Variant) -> tuple[FrameRequest, Optional[str]]:
    focused = {"A": scene.target_a, "B": scene.target_b, None: None}[variant.focus]
    cue = cue_style(scene.cue_by_profile[variant.profile]) if focused else None
    if variant.distractor:
        return FrameRequest(variant.profile, focused, cue, scene.distractor_target,
                            distractor_style(scene.distractor_style)), focused
    return FrameRequest(variant.profile, focused, cue), focused


def generate_scene(scene: Scene, variants: Iterable[str], out_dir: Path, env: dict) -> list[dict]:
    rows = []
    for name in variants:
        variant = VARIANTS[name]
        request, focused = frame_request(scene, variant)
        frame = render_frame(scene, request)
        frame_id = f"{scene.spec.scene_id}.{name}"
        image_file, annotation_file, cue_file = f"{frame_id}.png", f"{frame_id}.json", f"{frame_id}.cue.json"
        png = _png_bytes(frame.image)
        image_sha = sha256_bytes(png)
        ann = _json_bytes(annotation(scene, frame, image_file, image_sha, variant.profile, focused, GENERATOR_VERSION))
        ann_sha = sha256_bytes(ann)
        distractor = None
        if request.distractor_id:
            distractor = {"elementId": request.distractor_id, "style": request.distractor.name,
                          "marksSelected": request.distractor.marks_selected}
        cue = _json_bytes(cue_sidecar(scene, frame, frame_id=frame_id, variant=name, profile=variant.profile,
                                      focused_id=focused, focus_role=variant.focus, distractor=distractor,
                                      image_file=image_file, image_sha256=image_sha, annotation_file=annotation_file,
                                      annotation_sha256=ann_sha, generator_version=GENERATOR_VERSION,
                                      environment=env))
        for sub, name_, data in (("images", image_file, png), ("annotations", annotation_file, ann),
                                 ("cues", cue_file, cue)):
            (out_dir / sub / name_).write_bytes(data)
        rows.append({"frameId": frame_id, "sceneId": scene.spec.scene_id, "variant": name,
                     "splitGroup": scene.spec.split_group,
                     "image": f"images/{image_file}", "imageSHA256": image_sha,
                     "annotation": f"annotations/{annotation_file}", "annotationSHA256": ann_sha,
                     "cue": f"cues/{cue_file}", "cueSHA256": sha256_bytes(cue)})
    return rows


def pairs_for(scene: Scene, generated: set[str]) -> list[dict]:
    roles = {"A": scene.target_a, "B": scene.target_b, "distractor": scene.distractor_target}
    scene_id = scene.spec.scene_id
    return [{"kind": kind, "sceneId": scene_id, "splitGroup": scene.spec.split_group,
             "first": f"{scene_id}.{first}", "second": f"{scene_id}.{second}",
             "subjectRole": role, "subjectElementId": roles[role]}
            for kind, first, second, role in PAIR_RULES if first in generated and second in generated]


def generate(config: GenerationConfig, out_dir: Path, preset: Optional[str] = None) -> dict:
    out_dir = Path(out_dir)
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"{out_dir} is not empty; choose a new directory")
    for sub in ("images", "annotations", "cues"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    env = environment()
    frames, pairs, groups = [], [], set()
    for spec in config.scene_specs():
        scene = build_scene(spec)
        frames.extend(generate_scene(scene, config.variants, out_dir, env))
        pairs.extend(pairs_for(scene, set(config.variants)))
        groups.add(spec.split_group)
    manifest = {
        "contract": RUN_CONTRACT,
        "generatorVersion": GENERATOR_VERSION,
        "preset": preset,
        "config": asdict(config),
        "environment": env,
        "eligibility": {"training": False, "evaluation": False},
        "counts": {"scenes": len(frames) // max(1, len(config.variants)), "frames": len(frames),
                   "pairs": {kind: sum(1 for p in pairs if p["kind"] == kind) for kind, *_ in PAIR_RULES},
                   "splitGroups": len(groups)},
        "frames": frames,
        "pairs": pairs,
    }
    (out_dir / "manifest.json").write_bytes(_json_bytes(manifest))
    return manifest
