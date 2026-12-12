"""Annotation 1.3 sidecars to hcf-frames-v1: state mapping, profile declaration and identity checks."""
import json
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
        sidecars, declaration = fx.generate(self.root, layouts=2)
        fx.write_declaration(declaration, focus_style='standard')
        self.assertFalse(any(hf.profile_verified(f) for f in hf.build(sidecars, declaration)['frames']))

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


if __name__ == '__main__':
    unittest.main()
