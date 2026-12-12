"""Writers for the two per-frame records.

* Annotation: ``Research/schemas/annotation.schema.v1.3.json``, unchanged. This is
  the contract the Focus/HCF experiment templates and scorer consume.
* Cue sidecar: ``synth-hcf-cue-v1`` (``Research/schemas/synth-hcf-cue-v1.md``). It
  carries what v1.3 cannot: profile, cue geometry, pairing and eligibility.
"""
from __future__ import annotations

import hashlib
from typing import Optional

from .geometry import Rect, visible_fraction
from .render import RenderedFrame
from .scenes import Scene

ANNOTATION_SCHEMA_VERSION = "1.3"
TAXONOMY_VERSION = "1.1"
CUE_CONTRACT = "synth-hcf-cue-v1"
EXCLUDE_BELOW_VISIBLE_FRACTION = 0.2
TVOS_SAFE_AREA_POINTS = {"top": 60.0, "left": 80.0, "bottom": 60.0, "right": 80.0}
# tvOS has no status bar; v1.3 still requires the block, so it holds fixed placeholders.
PLACEHOLDER_SIMULATOR_STATE = {"time": "09:41", "batteryLevel": 100, "batteryState": "charging",
                               "cellularBars": 0, "wifiBars": 3, "operatorName": ""}
ELIGIBILITY_REASON = ("Authored synthetic focus cues. HCF337 section 3 does not accept drawn rings as truth; "
                      "admission is a separate NUIAK decision.")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _element(scene: Scene, control_id: str, body: Rect, frame: RenderedFrame, focused_id: Optional[str]) -> Optional[dict]:
    spec = scene.spec
    control = scene.control(control_id)
    fraction = visible_fraction(body, spec.width, spec.height)
    if fraction == 0.0:
        return None
    visible = body.clipped(spec.width, spec.height)
    scale = spec.capture_scale
    state: dict = {"isEnabled": True, "isSelected": control.id in frame.selected_ids}
    if control.focusable:
        state["isFocused"] = control.id == focused_id
    excluded = fraction < EXCLUDE_BELOW_VISIBLE_FRACTION
    return {
        "id": control.id,
        "elementType": control.element_type,
        "framework": "tvOS-UIKit",
        "boundsPixels": visible.as_dict(),
        "boundsPoints": {"x": visible.x / scale, "y": visible.y / scale,
                         "width": visible.width / scale, "height": visible.height / scale},
        "boundsVisionNormalized": visible.vision_normalized(spec.width, spec.height),
        "visibleText": control.text,
        "accessibilityLabel": control.accessibility_label or control.text,
        "accessibilityHint": None,
        "traits": list(control.traits),
        "state": state,
        "occluded": fraction < 1.0,
        "occlusionType": "imageBoundary" if fraction < 1.0 else None,
        "excluded": excluded,
        "exclusionReason": "visibleFractionBelow20Percent" if excluded else None,
        "knownIssues": [],
    }


def annotation(scene: Scene, frame: RenderedFrame, file_name: str, image_sha256: str, profile: str,
               focused_id: Optional[str], generator_version: str) -> dict:
    spec = scene.spec
    elements = [e for e in (_element(scene, c.id, frame.bodies[c.id], frame, focused_id) for c in scene.controls) if e]
    return {
        "schemaVersion": ANNOTATION_SCHEMA_VERSION,
        "imageSHA256": image_sha256,
        "image": {
            "fileName": file_name,
            "pixelWidth": spec.width,
            "pixelHeight": spec.height,
            "scale": spec.capture_scale,
            "platform": "tvOS",
            "osVersion": "26.0",
            "deviceName": "SynthHCF Authored Renderer",
            "interfaceIdiom": "tv",
            "orientation": "landscape",
            "colorScheme": spec.theme,
            "dynamicTypeSize": "large",
            "locale": "en_US",
            "layoutDirection": "ltr",
            "safeAreaInsets": dict(TVOS_SAFE_AREA_POINTS),
            "reduceTransparency": False,
            "increaseContrast": profile == "high_contrast",
            "boldText": False,
            "buttonShapes": False,
            "onOffLabels": False,
            "smartInvert": False,
        },
        "generatorProfile": {
            "templateFamily": f"synth-hcf.{spec.family}",
            "seed": spec.seed,
            "generatorVersion": generator_version,
            "isolationTemplate": False,
            "lowDensity": len(elements) < 4,
            "simulatorState": dict(PLACEHOLDER_SIMULATOR_STATE),
        },
        "elements": elements,
        "taxonomyVersion": TAXONOMY_VERSION,
    }


def cue_sidecar(scene: Scene, frame: RenderedFrame, *, frame_id: str, variant: str, profile: str,
                focused_id: Optional[str], focus_role: Optional[str], distractor: Optional[dict],
                image_file: str, image_sha256: str, annotation_file: str, annotation_sha256: str,
                generator_version: str, environment: dict) -> dict:
    spec = scene.spec
    cue = frame.cue.as_dict(spec.width, spec.height) if frame.cue else None
    encoded = frame.cue.body.clipped(spec.width, spec.height).encoded_short_side(spec.width, spec.height) \
        if frame.cue else None
    return {
        "contract": CUE_CONTRACT,
        "generatorVersion": generator_version,
        "frameId": frame_id,
        "sceneId": spec.scene_id,
        "variant": variant,
        "splitGroup": spec.split_group,
        "layout": {"family": spec.family, "position": spec.position, "controlScale": spec.control_scale,
                   "theme": spec.theme, "seed": spec.seed},
        "image": {"fileName": image_file, "sha256": image_sha256, "pixelWidth": spec.width,
                  "pixelHeight": spec.height, "captureScale": spec.capture_scale, "colorSpace": "sRGB",
                  "bitDepth": 8, "alpha": False},
        "annotation": {"fileName": annotation_file, "sha256": annotation_sha256,
                       "schemaVersion": ANNOTATION_SCHEMA_VERSION},
        "profile": {"focusStyle": profile, "source": "authored", "verified": False, "profileEvidenceSHA256": None},
        "focus": {
            "state": "focused" if focused_id else "no_focus_authored",
            "elementId": focused_id,
            "role": focus_role,
            "cue": cue,
            "encodedShortSide": encoded,
        },
        "distractor": distractor,
        "eligibility": {"training": False, "evaluation": False, "reason": ELIGIBILITY_REASON},
        "provenance": {"labelSource": "render-time", "rendering": "authored-procedural",
                       "artwork": "procedural gradients and shapes", "text": "Pillow default font",
                       "environment": environment},
    }
