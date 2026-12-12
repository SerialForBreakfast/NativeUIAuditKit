"""Check a generated run against annotation schema v1.3, the synth-hcf-cue-v1 sidecar
contract, file hashes and the pixel claims behind each pair."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from .geometry import Rect
from .records import CUE_CONTRACT

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = REPO_ROOT / "Research" / "schemas" / "annotation.schema.v1.3.json"
CATEGORY_MAP_PATH = REPO_ROOT / "Research" / "schemas" / "category_map.json"
STRUCTURE_CHECK_PATH = REPO_ROOT / "scripts" / "annotation_schema_validation.py"
PIXEL_DIFF_MARGIN = 1


@dataclass
class ValidationReport:
    schema_validator: str
    frames_checked: int = 0
    pairs_checked: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict:
        return {"ok": self.ok, "schemaValidator": self.schema_validator, "framesChecked": self.frames_checked,
                "pairsChecked": self.pairs_checked, "errors": self.errors}


def _schema_validator():
    try:
        import jsonschema
    except ImportError:
        return None, "structural-only (jsonschema not installed)"
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return jsonschema.Draft7Validator(schema), "jsonschema Draft7 + annotation_schema_validation"


def _structure_check():
    spec = importlib.util.spec_from_file_location("annotation_schema_validation", STRUCTURE_CHECK_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rect(d: dict) -> Rect:
    return Rect(d["x"], d["y"], d["width"], d["height"])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _diff_box(first: np.ndarray, second: np.ndarray) -> Optional[Rect]:
    changed = np.any(first != second, axis=2)
    if not changed.any():
        return None
    ys, xs = np.nonzero(changed)
    return Rect(int(xs.min()), int(ys.min()), int(xs.max()) + 1 - int(xs.min()), int(ys.max()) + 1 - int(ys.min()))


class _RunChecker:
    def __init__(self, run_dir: Path, allow_structural_only: bool) -> None:
        self.run_dir = run_dir
        self.validator, label = _schema_validator()
        self.structure = _structure_check()
        self.categories = {c["name"] for c in json.loads(CATEGORY_MAP_PATH.read_text(encoding="utf-8"))["categories"]}
        self.report = ValidationReport(label)
        if self.validator is None and not allow_structural_only:
            self.fail("schema", "jsonschema is not installed, so schema v1.3 was not checked; install "
                                "scripts/requirements-synth-hcf.txt or pass --structural-only")
        self.annotations: dict[str, dict] = {}
        self.cues: dict[str, dict] = {}
        self.pixels: dict[str, np.ndarray] = {}

    def fail(self, where: str, message: str) -> None:
        self.report.errors.append(f"{where}: {message}")

    def frame(self, row: dict) -> None:
        fid = row["frameId"]
        paths = {k: self.run_dir / row[k] for k in ("image", "annotation", "cue")}
        for key, path in paths.items():
            if not path.is_file():
                return self.fail(fid, f"missing {key} file {row[key]}")
            if _sha(path) != row[f"{key}SHA256"]:
                self.fail(fid, f"{key} SHA-256 differs from manifest")
        with Image.open(paths["image"]) as image:
            if image.format != "PNG" or image.mode != "RGB":
                self.fail(fid, f"image must be 8-bit RGB PNG without alpha, got {image.format} {image.mode}")
            pixels = np.asarray(image.convert("RGB"))
        ann = json.loads(paths["annotation"].read_text(encoding="utf-8"))
        cue = json.loads(paths["cue"].read_text(encoding="utf-8"))
        self.annotations[fid], self.cues[fid], self.pixels[fid] = ann, cue, pixels
        self._annotation(fid, ann, row, pixels.shape)
        self._cue(fid, cue, ann, row)
        self.report.frames_checked += 1

    def _annotation(self, fid: str, ann: dict, row: dict, shape) -> None:
        if self.validator is not None:
            for error in sorted(self.validator.iter_errors(ann), key=lambda e: list(e.path)):
                self.fail(fid, f"schema v1.3: {'/'.join(map(str, error.path))}: {error.message}")
        try:
            self.structure.validate_sidecar_structure(ann)
        except self.structure.AnnotationSchemaError as exc:
            self.fail(fid, f"annotation_schema_validation: {exc}")
        if ann.get("imageSHA256") != row["imageSHA256"]:
            self.fail(fid, "annotation imageSHA256 does not match the PNG")
        image = ann.get("image", {})
        if (image.get("pixelHeight"), image.get("pixelWidth")) != tuple(shape[:2]):
            self.fail(fid, "annotation dimensions do not match the PNG")
        if image.get("fileName") != Path(row["image"]).name:
            self.fail(fid, "annotation fileName does not match the PNG")
        width, height = shape[1], shape[0]
        for element in ann.get("elements", []):
            if element["elementType"] not in self.categories:
                self.fail(fid, f"{element['id']}: elementType {element['elementType']} not in category_map.json")
            box = _rect(element["boundsPixels"])
            if box.area == 0 or not Rect(0, 0, width, height).contains(box):
                self.fail(fid, f"{element['id']}: boundsPixels empty or outside the image")
            if element["occluded"] != (element["occlusionType"] is not None):
                self.fail(fid, f"{element['id']}: occlusionType must accompany occluded")
            if element["excluded"] != (element["exclusionReason"] is not None):
                self.fail(fid, f"{element['id']}: exclusionReason must accompany excluded")

    def _cue(self, fid: str, cue: dict, ann: dict, row: dict) -> None:
        if cue.get("contract") != CUE_CONTRACT:
            return self.fail(fid, f"cue contract must be {CUE_CONTRACT}")
        if cue["image"]["sha256"] != row["imageSHA256"] or cue["annotation"]["sha256"] != row["annotationSHA256"]:
            self.fail(fid, "cue sidecar hashes do not match the frame files")
        if cue["profile"]["verified"] is not False or cue["profile"]["profileEvidenceSHA256"] is not None:
            self.fail(fid, "authored frames must not claim a verified profile")
        if cue["eligibility"]["training"] or cue["eligibility"]["evaluation"]:
            self.fail(fid, "authored frames must not be marked eligible")
        if cue["splitGroup"] != row["splitGroup"]:
            self.fail(fid, "cue splitGroup differs from manifest")
        elements = {e["id"]: e for e in ann["elements"]}
        focused = [e["id"] for e in ann["elements"] if e["state"].get("isFocused")]
        focus = cue["focus"]
        if focus["state"] == "focused":
            if focused != [focus["elementId"]]:
                self.fail(fid, f"exactly {focus['elementId']} must be focused, annotation has {focused}")
            geometry = focus["cue"]
            if geometry is None:
                return self.fail(fid, "focused frame lacks cue geometry")
            if not _rect(geometry["cueOuterPixels"]).contains(_rect(geometry["bodyPixels"])):
                self.fail(fid, "cue outer box must contain the body")
            element = elements.get(focus["elementId"])
            if element and element["boundsPixels"] != geometry["visibleBodyPixels"]:
                self.fail(fid, "annotated focused bounds differ from the cue body")
            if element and element["excluded"]:
                self.fail(fid, "focused element must not be excluded")
            self._uncovered_by_cue(fid, ann, focus["elementId"], geometry)
        elif focus["state"] == "no_focus_authored":
            if focused or focus["elementId"] is not None or focus["cue"] is not None:
                self.fail(fid, "no-focus frame must have no focused element and no cue")
        else:
            self.fail(fid, f"unknown focus state {focus['state']}")
        distractor = cue.get("distractor")
        if distractor:
            element = elements.get(distractor["elementId"])
            if element is None:
                self.fail(fid, "distractor element is not annotated")
            elif element["state"].get("isFocused"):
                self.fail(fid, "distractor element must not be focused")
            elif element["state"]["isSelected"] != distractor["marksSelected"]:
                self.fail(fid, "distractor isSelected disagrees with its style")

    def _uncovered_by_cue(self, fid: str, ann: dict, focused_id: str, geometry: dict) -> None:
        """The focused control is drawn last, so any other annotated element under its cue
        would be partly painted over while still annotated as unoccluded. Backgrounds that
        contain the whole focused body are exempt."""
        outer = _rect(geometry["visibleCueOuterPixels"])
        body = _rect(geometry["visibleBodyPixels"])
        for element in ann["elements"]:
            if element["id"] == focused_id or element["excluded"]:
                continue
            box = _rect(element["boundsPixels"])
            if box.intersects(outer) and not box.contains(body):
                self.fail(fid, f"{element['id']}: annotated element lies under the focus cue")

    def pair(self, pair: dict) -> None:
        first, second = pair["first"], pair["second"]
        where = f"pair {pair['kind']} {first} -> {second}"
        if first not in self.annotations or second not in self.annotations:
            return self.fail(where, "references a frame that is missing or failed to load")
        if {self.cues[first]["sceneId"], self.cues[second]["sceneId"]} != {pair["sceneId"]}:
            self.fail(where, "frames come from different scenes")
        ids = lambda fid: [e["id"] for e in self.annotations[fid]["elements"]]
        if ids(first) != ids(second):
            self.fail(where, "matched frames must annotate the same element identities")
        if pair["kind"] == "profile_counterpart":
            a, b = self.cues[first]["focus"], self.cues[second]["focus"]
            if a["elementId"] != b["elementId"] or {self.cues[first]["profile"]["focusStyle"],
                                                    self.cues[second]["profile"]["focusStyle"]} != {"high_contrast",
                                                                                                    "standard"}:
                self.fail(where, "profile counterparts must focus the same element under both profiles")
        if pair["kind"] in ("matched_negative", "distractor_negative"):
            self._confined(where, pair, first, second)
        self.report.pairs_checked += 1

    def _confined(self, where: str, pair: dict, first: str, second: str) -> None:
        """The two frames may differ only inside the subject's cue or body."""
        height, width = self.pixels[first].shape[:2]
        if pair["kind"] == "matched_negative":
            allowed = _rect(self.cues[first]["focus"]["cue"]["cueOuterPixels"])
        else:
            element = next(e for e in self.annotations[second]["elements"] if e["id"] == pair["subjectElementId"])
            allowed = _rect(element["boundsPixels"])
        allowed = allowed.expanded(PIXEL_DIFF_MARGIN).clipped(width, height)
        changed = _diff_box(self.pixels[first], self.pixels[second])
        if changed is None:
            self.fail(where, "frames are pixel-identical; a hard negative must differ")
        elif not allowed.contains(changed):
            self.fail(where, f"pixels changed outside the subject: changed {changed}, allowed {allowed}")


def validate_run(run_dir: Path, allow_structural_only: bool = False) -> ValidationReport:
    """Without jsonschema the full v1.3 check cannot run, and the report fails unless
    ``allow_structural_only`` is set explicitly."""
    run_dir = Path(run_dir)
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    checker = _RunChecker(run_dir, allow_structural_only)
    if manifest.get("contract") != "synth-hcf-run-v1":
        checker.fail("manifest", "contract must be synth-hcf-run-v1")
    for row in manifest["frames"]:
        checker.frame(row)
    for pair in manifest["pairs"]:
        checker.pair(pair)
    groups_by_scene: dict[str, set[str]] = {}
    for row in manifest["frames"]:
        groups_by_scene.setdefault(row["sceneId"], set()).add(row["splitGroup"])
    for scene_id, groups in groups_by_scene.items():
        if len(groups) != 1:
            checker.fail(scene_id, f"frames of one scene span split groups {sorted(groups)}")
    return checker.report
