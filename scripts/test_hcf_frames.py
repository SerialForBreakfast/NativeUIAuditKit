"""Annotation 1.3 sidecars to hcf-frames-v1: state mapping, profile declaration and identity checks."""
import json
import os
import shutil
import tempfile
from pathlib import Path
import unittest

import hcf_fixture_frames as fx
import hcf_frames as hf
import research_queue as q


class FramesTests(unittest.TestCase):
    def setUp(self):
        (q.ROOT / '.build').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=q.ROOT / '.build', prefix='hcf-frames-')
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_states_from_fixture_kinds(self):
        _, doc = fx.frames(self.root, layouts=8)
        by_kind = {f['layoutFamily']: f for f in doc['frames']}
        self.assertEqual(by_kind['fixture-000']['focusState'], 'focused')
        self.assertEqual(by_kind['fixture-002']['focusState'], 'verified_no_focus')
        self.assertEqual(by_kind['fixture-006']['focusState'], 'unknown')
        self.assertEqual(by_kind['fixture-007']['focusState'], 'focused_cue_obscured')
        self.assertTrue(all(hf.profile_verified(f) for f in doc['frames']))
        focused = by_kind['fixture-000']
        self.assertEqual([c['box'] for c in focused['controls'] if c['focused']], [focused['targetBox']])

    def test_no_focus_is_unknown_without_the_declaration(self):
        sidecars, declaration = fx.generate(self.root, layouts=3)
        decl = json.loads(declaration.read_text())
        declaration.write_text(json.dumps(dict(decl, noFocusMeansVerified=False)))
        doc = hf.build(sidecars, declaration)
        self.assertEqual(doc['counts']['verified_no_focus'], 0)
        self.assertEqual(doc['counts']['unknown'], 1)

    def test_standard_focus_style_is_not_verified(self):
        sidecars, declaration = fx.generate(self.root, layouts=2, focus_style='standard')
        self.assertFalse(any(hf.profile_verified(f) for f in hf.build(sidecars, declaration)['frames']))

    def test_declaration_must_agree_with_increase_contrast(self):
        sidecars, declaration = fx.generate(self.root, layouts=2)
        fx.write_declaration(declaration, focus_style='standard')
        with self.assertRaisesRegex(ValueError, 'declaration_contrast_mismatch'):
            hf.build(sidecars, declaration)

    def test_declared_frames_are_never_decision_evidence(self):
        _, doc = fx.frames(self.root, layouts=4)
        self.assertEqual({(f['profileSource'], f['authored']) for f in doc['frames']}, {('declaration', True)})
        self.assertFalse(any(hf.decision_evidence(f) for f in doc['frames']))

    def test_layout_id_leaves_out_the_seed(self):
        _, doc = fx.frames(self.root, layouts=2)
        self.assertEqual([f['layoutId'] for f in doc['frames']], [f['layoutFamily'] for f in doc['frames']])
        self.assertEqual({f['seed'] for f in doc['frames']}, {7})

    def test_image_edge_clip_stays_focused_and_other_occlusion_is_obscured(self):
        element = dict(boundsPixels=dict(x=1800, y=400, width=120, height=200), occluded=True, occlusionType='imageBoundary')
        self.assertEqual(hf._focus_state([element], 1920, 1080, True), ('focused', [1800.0, 400.0, 120.0, 200.0], 'clipped'))
        overflowing = dict(element, boundsPixels=dict(x=1800, y=400, width=300, height=200))
        self.assertEqual(hf._focus_state([overflowing], 1920, 1080, True)[2], 'clipped')
        covered = dict(element, occlusionType='splitView')
        self.assertEqual(hf._focus_state([covered], 1920, 1080, True)[0], 'focused_cue_obscured')

    def test_fixture_sidecars_pass_the_full_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest('jsonschema is not installed')
        from annotation_schema_validation import SCHEMAS
        validator = jsonschema.Draft7Validator(json.loads(SCHEMAS['1.3'].read_text()))
        for path in fx.generate(self.root, layouts=8)[0]:
            self.assertEqual([e.message for e in validator.iter_errors(json.loads(path.read_text()))], [])

    def test_layout_family_decides_role(self):
        _, doc = fx.frames(self.root, layouts=12)
        for f in doc['frames']:
            self.assertEqual(f['role'], hf.role_for(f['layoutFamily']))

    def test_changed_image_is_rejected(self):
        sidecars, declaration = fx.generate(self.root, layouts=1)
        image = sidecars[0].with_suffix('.png')
        image.write_bytes(image.read_bytes() + b'\0')
        with self.assertRaisesRegex(ValueError, 'sidecar_image_mismatch'):
            hf.build(sidecars, declaration)

    def test_older_schema_is_rejected(self):
        sidecars, declaration = fx.generate(self.root, layouts=1)
        doc = json.loads(sidecars[0].read_text())
        sidecars[0].write_text(json.dumps(dict(doc, schemaVersion='1.2')))
        with self.assertRaisesRegex(ValueError, 'annotation_schema_1_3_required'):
            hf.build(sidecars, declaration)

    def test_validate_rejects_unexpected_fields(self):
        _, doc = fx.frames(self.root, layouts=1)
        doc['frames'][0]['extra'] = 1
        with self.assertRaisesRegex(ValueError, 'frame_fields'):
            hf.validate_frames(doc)


SYNTH_FIXTURES = Path(os.environ.get('NUIAK_SYNTH_HCF_FIXTURES', hf.q.ROOT / 'scripts/synth_hcf/fixtures/v1'))


@unittest.skipUnless((SYNTH_FIXTURES / 'manifest.json').is_file(), 'synth-hcf-cue-v1 fixtures are not in this checkout')
class SynthCueRunTests(unittest.TestCase):
    """The committed synthetic generator fixtures, read through the annotation 1.3 and synth-hcf-cue-v1 contracts only."""

    def setUp(self):
        (q.ROOT / '.build').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=q.ROOT / '.build', prefix='hcf-synth-')
        self.run_dir = Path(self.temp.name) / 'run'
        shutil.copytree(SYNTH_FIXTURES, self.run_dir)
        self.declaration = fx.write_declaration(Path(self.temp.name) / 'declaration.json')
        self.sidecars = sorted((self.run_dir / 'annotations').glob('*.json'))

    def tearDown(self):
        self.temp.cleanup()

    def test_run_layout_maps_with_per_frame_style(self):
        frames = {f['id'].rsplit('.', 1)[-1] + '/' + f['layoutFamily']: f for f in hf.build(self.sidecars, self.declaration)['frames']}
        focused = frames['hcf_focus_a/synth-hcf.poster_shelf']
        self.assertEqual((focused['focusState'], focused['focusStyle']), ('focused', 'high_contrast'))
        self.assertEqual((focused['profileSource'], focused['authored']), ('authored', True))
        self.assertEqual(focused['layoutId'], 'synth-hcf.poster_shelf/leading')
        self.assertEqual(frames['std_focus_a/synth-hcf.poster_shelf']['focusStyle'], 'standard')
        self.assertEqual(frames['hcf_no_focus/synth-hcf.poster_shelf']['focusState'], 'verified_no_focus')
        self.assertTrue(all(f['image']['path'].endswith('.png') and '/images/' in f['image']['path'] for f in frames.values()))

    def test_focus_style_filter_keeps_the_hcf_half(self):
        doc = hf.build(self.sidecars, self.declaration, focus_styles=('high_contrast',))
        self.assertEqual({f['focusStyle'] for f in doc['frames']}, {'high_contrast'})
        self.assertEqual(len(doc['frames']), 4)

    def test_changed_annotation_breaks_the_cue_pin(self):
        path = self.sidecars[0]
        path.write_text(path.read_text() + ' ')
        with self.assertRaisesRegex(ValueError, 'cue_annotation_mismatch'):
            hf.build(self.sidecars, self.declaration)


if __name__ == '__main__':
    unittest.main()
