"""Tests for the authored synthetic HCF generator (``synth_hcf``).

Run: PYTHONPATH=scripts python3 -m pytest scripts/test_synth_hcf.py
 or: PYTHONPATH=scripts python3 -m unittest scripts/test_synth_hcf.py
"""
from __future__ import annotations

import dataclasses
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from synth_hcf import PRESETS, GenerationConfig, SceneSpec, build_scene, generate, validate_run
from synth_hcf.cues import CUE_STYLES, FOCUS_WHITE, MOAT_DARK
from synth_hcf.generator import VARIANTS, environment
from synth_hcf.geometry import Rect
from synth_hcf.rng import SeededRng
from synth_hcf.scenes import FAMILIES, POSITIONS, control_scale_for_encoded_side
from synth_hcf_generate import main as cli_main

FIXTURE_DIR = Path(__file__).resolve().parent / "synth_hcf" / "fixtures" / "v1"
PIXEL_KEYS = {"imageSHA256", "sha256", "annotationSHA256", "cueSHA256", "environment"}


def _strip_pixel_dependent(value):
    if isinstance(value, dict):
        return {k: _strip_pixel_dependent(v) for k, v in value.items() if k not in PIXEL_KEYS}
    if isinstance(value, list):
        return [_strip_pixel_dependent(v) for v in value]
    return value


class _TempDirTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="synth-hcf-test-")
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)


class DeterminismTests(_TempDirTestCase):
    def test_rng_sequence_is_pinned(self):
        rng = SeededRng("stability", 7)
        self.assertEqual(rng.unit(), 0.6563131981161545)
        self.assertEqual(rng.integer(0, 100), 54)

    def test_same_seed_renders_identical_bytes_and_different_seed_does_not(self):
        config = GenerationConfig(families=("poster_shelf",), positions=("leading",), seeds=(5,),
                                  variants=("hcf_focus_a",), supersample=1)
        first = generate(config, self.tmp / "a")
        second = generate(config, self.tmp / "b")
        other = generate(dataclasses.replace(config, seeds=(6,)), self.tmp / "c")
        self.assertEqual(first["frames"][0]["imageSHA256"], second["frames"][0]["imageSHA256"])
        self.assertNotEqual(first["frames"][0]["imageSHA256"], other["frames"][0]["imageSHA256"])


class SceneTests(unittest.TestCase):
    def test_every_family_and_position_has_distinct_onscreen_targets(self):
        for family in FAMILIES:
            for position in POSITIONS:
                scene = build_scene(SceneSpec(family, 0, position, supersample=1))
                targets = {scene.target_a, scene.target_b, scene.distractor_target}
                self.assertEqual(len(targets), 3, f"{family}/{position}")
                self.assertEqual(set(scene.cue_by_profile), {"high_contrast", "standard"})

    def test_edge_clipped_target_shows_the_declared_fraction(self):
        for family in FAMILIES:
            scene = build_scene(SceneSpec(family, 0, "edge_clipped", supersample=1))
            body = scene.control(scene.target_a).body
            visible = body.clipped(1920, 1080)
            self.assertAlmostEqual(visible.area / body.area, 0.6, delta=0.02, msg=family)

    def test_encoded_size_helper_hits_hcf337_targets(self):
        for family in FAMILIES:
            for target in (3, 6, 12, 24):
                for width, height in ((1920, 1080), (3840, 2160)):
                    scale = control_scale_for_encoded_side(family, target, width, height)
                    scene = build_scene(SceneSpec(family, 0, "leading", scale, width, height, supersample=1))
                    body = scene.control(scene.target_a).body
                    self.assertAlmostEqual(body.encoded_short_side(width, height), target, delta=0.5)

    def test_invalid_specs_are_rejected(self):
        with self.assertRaises(ValueError):
            SceneSpec("not_a_family", 0)
        with self.assertRaises(ValueError):
            SceneSpec("poster_shelf", 0, width=1280, height=720)
        with self.assertRaises(ValueError):
            GenerationConfig(variants=("hcf_focus_z",))


class GeometryTests(unittest.TestCase):
    def test_vision_normalized_uses_bottom_left_origin(self):
        self.assertEqual(Rect(0, 0, 1920, 108).vision_normalized(1920, 1080),
                         {"x": 0.0, "y": 0.9, "width": 1.0, "height": 0.1})

    def test_clipping_keeps_only_the_visible_part(self):
        self.assertEqual(Rect(1800, 10, 200, 50).clipped(1920, 1080), Rect(1800, 10, 120, 50))


class GeneratedRunTests(_TempDirTestCase):
    """One run that covers every family, variant and pair kind, including clipped targets."""

    @classmethod
    def setUpClass(cls):
        cls._run_tmp = tempfile.TemporaryDirectory(prefix="synth-hcf-run-")
        cls.run_dir = Path(cls._run_tmp.name) / "run"
        cls.manifest = generate(GenerationConfig(positions=("leading", "edge_clipped"), seeds=(3,), supersample=1),
                                cls.run_dir)

    @classmethod
    def tearDownClass(cls):
        cls._run_tmp.cleanup()

    def _cue(self, frame):
        return json.loads((self.run_dir / frame["cue"]).read_text())

    def _annotation(self, frame):
        return json.loads((self.run_dir / frame["annotation"]).read_text())

    def test_run_validates_against_schema_and_pixel_claims(self):
        report = validate_run(self.run_dir)
        self.assertTrue(report.ok, report.errors[:5])
        self.assertEqual(report.frames_checked, 8 * len(VARIANTS))
        self.assertEqual(report.pairs_checked, len(self.manifest["pairs"]))

    def test_pair_counts_follow_the_pilot_shape(self):
        counts = self.manifest["counts"]["pairs"]
        self.assertEqual(counts, {"profile_counterpart": 16, "focus_transition": 16, "matched_negative": 8,
                                  "distractor_negative": 16})

    def test_ring_and_moat_pixels_sit_where_the_sidecar_says(self):
        checked = 0
        for frame in self.manifest["frames"]:
            cue = self._cue(frame)["focus"]["cue"]
            if not cue or cue["style"] not in ("ring", "moat") or cue["visibleBodyPixels"] != cue["bodyPixels"]:
                continue
            pixels = np.asarray(Image.open(self.run_dir / frame["image"]))
            outer, body = cue["cueOuterPixels"], cue["bodyPixels"]
            mid_x = body["x"] + body["width"] // 2
            stroke_y = outer["y"] + cue["strokePx"] // 2
            self.assertTrue(np.all(pixels[stroke_y, mid_x] >= np.array(FOCUS_WHITE) - 4), frame["frameId"])
            if cue["style"] == "moat":
                moat_y = outer["y"] + cue["strokePx"] + cue["moatPx"] // 2
                self.assertTrue(np.all(np.abs(pixels[moat_y, mid_x].astype(int) - MOAT_DARK) <= 4), frame["frameId"])
            checked += 1
        self.assertGreaterEqual(checked, 4)

    def test_annotated_focus_body_excludes_ring_and_moat(self):
        for frame in self.manifest["frames"]:
            cue = self._cue(frame)
            geometry = cue["focus"]["cue"]
            if not geometry or geometry["protocolCategory"] != "ring":
                continue
            element = next(e for e in self._annotation(frame)["elements"] if e["id"] == cue["focus"]["elementId"])
            self.assertEqual(element["boundsPixels"], geometry["visibleBodyPixels"])
            inset = CUE_STYLES[geometry["style"]].outer_inset_px
            self.assertGreater(inset, 0)
            self.assertLess(geometry["bodyPixels"]["width"], geometry["cueOuterPixels"]["width"])

    def test_clipped_targets_are_marked_occluded_with_visible_bounds(self):
        clipped = [f for f in self.manifest["frames"] if ".edge_clipped." in f["frameId"] and f["variant"] == "hcf_no_focus"]
        self.assertEqual(len(clipped), 4)
        for frame in clipped:
            target = self._cue(frame)
            scene_target = next(p["subjectElementId"] for p in self.manifest["pairs"]
                                if p["sceneId"] == target["sceneId"] and p["kind"] == "matched_negative")
            element = next(e for e in self._annotation(frame)["elements"] if e["id"] == scene_target)
            self.assertTrue(element["occluded"])
            self.assertEqual(element["occlusionType"], "imageBoundary")
            self.assertFalse(element["excluded"])

    def test_authored_frames_never_claim_verified_profile_or_eligibility(self):
        for frame in self.manifest["frames"]:
            cue = self._cue(frame)
            self.assertFalse(cue["profile"]["verified"])
            self.assertIsNone(cue["profile"]["profileEvidenceSHA256"])
            self.assertEqual(cue["eligibility"]["training"], False)
            self.assertEqual(cue["eligibility"]["evaluation"], False)

    def test_profile_counterparts_share_scene_and_split_group(self):
        for pair in self.manifest["pairs"]:
            self.assertTrue(pair["first"].startswith(pair["sceneId"]))
            self.assertTrue(pair["second"].startswith(pair["sceneId"]))
        groups = {f["sceneId"]: f["splitGroup"] for f in self.manifest["frames"]}
        for scene_id, group in groups.items():
            family, seed = scene_id.split(".")[0], scene_id.rsplit("seed", 1)[1]
            self.assertEqual(group, f"synth-hcf/{family}/seed{seed}")


class ValidatorTamperTests(_TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.run = self.tmp / "fixture"
        shutil.copytree(FIXTURE_DIR, self.run)
        self.manifest = json.loads((self.run / "manifest.json").read_text())

    def _frame(self, variant, family="poster_shelf"):
        return next(f for f in self.manifest["frames"] if f["variant"] == variant and f["frameId"].startswith(family))

    def _rewrite_json(self, relative, edit):
        path = self.run / relative
        data = json.loads(path.read_text())
        edit(data)
        path.write_text(json.dumps(data, indent=2) + "\n")

    def test_committed_fixture_is_valid(self):
        report = validate_run(self.run)
        self.assertTrue(report.ok, report.errors)

    def test_pixel_change_outside_the_cue_breaks_the_matched_negative(self):
        frame = self._frame("hcf_no_focus")
        path = self.run / frame["image"]
        image = Image.open(path).convert("RGB")
        image.putpixel((1900, 1060), (255, 0, 0))
        image.save(path)
        errors = "\n".join(validate_run(self.run).errors)
        self.assertIn("image SHA-256 differs", errors)
        self.assertIn("pixels changed outside the subject", errors)

    def test_focused_box_that_includes_the_ring_is_rejected(self):
        frame = self._frame("hcf_focus_a")
        cue = json.loads((self.run / frame["cue"]).read_text())

        def widen(annotation):
            element = next(e for e in annotation["elements"] if e["id"] == cue["focus"]["elementId"])
            element["boundsPixels"] = cue["focus"]["cue"]["cueOuterPixels"]
        self._rewrite_json(frame["annotation"], widen)
        self.assertIn("annotated focused bounds differ from the cue body", "\n".join(validate_run(self.run).errors))

    def test_claimed_profile_verification_is_rejected(self):
        frame = self._frame("hcf_focus_a")
        self._rewrite_json(frame["cue"], lambda c: c["profile"].update(verified=True, profileEvidenceSHA256="a" * 64))
        self.assertIn("must not claim a verified profile", "\n".join(validate_run(self.run).errors))

    def test_fields_outside_schema_v13_are_rejected(self):
        frame = self._frame("hcf_focus_a", "settings_list")
        self._rewrite_json(frame["annotation"], lambda a: a.update(focusStyle="high_contrast"))
        report = validate_run(self.run)
        if report.schema_validator.startswith("structural-only"):
            self.skipTest("jsonschema not installed")
        self.assertTrue(any("schema v1.3" in e and "focusStyle" in e for e in report.errors), report.errors)


class FixtureGoldenTests(_TempDirTestCase):
    def test_fixture_preset_reproduces_the_committed_fixture(self):
        fresh = self.tmp / "fresh"
        generate(PRESETS["fixture"], fresh, preset="fixture")
        committed = json.loads((FIXTURE_DIR / "manifest.json").read_text())
        same_environment = committed["environment"] == environment()
        for relative in ["manifest.json"] + [row[k] for row in committed["frames"] for k in ("annotation", "cue")]:
            expected = json.loads((FIXTURE_DIR / relative).read_text())
            actual = json.loads((fresh / relative).read_text())
            if same_environment:
                self.assertEqual(actual, expected, relative)
            else:
                self.assertEqual(_strip_pixel_dependent(actual), _strip_pixel_dependent(expected), relative)
        if not same_environment:
            self.skipTest("pixel hashes not compared: Pillow, NumPy, zlib or FreeType differ from the fixture's")


class CommandLineTests(_TempDirTestCase):
    def test_generate_and_validate_exit_zero(self):
        out = self.tmp / "cli"
        argv = ["generate", "--preset", "fixture", "--families", "plain_buttons", "--out", str(out)]
        self.assertEqual(cli_main(argv), 0)
        self.assertEqual(cli_main(["validate", str(out)]), 0)

    def test_refuses_a_non_empty_output_directory(self):
        out = self.tmp / "busy"
        out.mkdir()
        (out / "keep.txt").write_text("x")
        with self.assertRaises(FileExistsError):
            cli_main(["generate", "--preset", "fixture", "--out", str(out)])


if __name__ == "__main__":
    unittest.main()
