"""Pick policies for the Focus and HCF arms, on drawn fixtures and stand-in detector rows."""
import tempfile
from pathlib import Path
import unittest

import hcf_arm_policies as pol
import hcf_fixture_frames as fx
import research_queue as q
from hcf_state_scorer import HC


class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (q.ROOT / '.build').mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=q.ROOT / '.build', prefix='hcf-policies-')
        _, doc = fx.frames(Path(cls.temp.name), layouts=24)
        cls.frames = doc['frames']
        detections = fx.detections(cls.frames, dict(path='scripts/tvbench.py', sha256=q.digest(q.MODULES / 'tvbench.py')))
        cls.detections, cls.class_names = pol.load_detections(detections)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def by_state(self, rows, state):
        return [r['band'] for f, r in zip(self.frames, rows) if f['focusState'] == state]

    def test_rules_pick_the_ring_and_abstain_without_one(self):
        rows, proposals = pol.rules_rows(self.frames)
        self.assertTrue(all(b == HC for b in self.by_state(rows, 'focused')))
        self.assertTrue(all(b == 'no_pick' for b in self.by_state(rows, 'verified_no_focus')))
        self.assertTrue(all(b != HC for b in self.by_state(rows, 'unknown')))
        self.assertEqual(set(proposals), {f['id'] for f in self.frames})

    def test_unverified_profile_never_picks(self):
        frames = [dict(f, focusStyle='standard') for f in self.frames[:3]]
        rows, _ = pol.rules_rows(frames)
        self.assertEqual({r['band'] for r in rows}, {'profile_unverified'})

    def test_probability_bands(self):
        self.assertEqual(pol.decide_by_probability([0.9, 0.1]), (HC, 0))
        self.assertEqual(pol.decide_by_probability([0.9, 0.75]), ('low_confidence', 0))
        self.assertEqual(pol.decide_by_probability([0.72, 0.1]), ('low_confidence', 0))
        self.assertEqual(pol.decide_by_probability([0.2]), ('no_pick', None))
        self.assertEqual(pol.decide_by_probability([]), ('no_pick', None))

    def test_rescore_over_controls_uses_the_probability_function(self):
        def oracle(path, boxes):
            frame = next(f for f in self.frames if pol.image_path(f) == path)
            return [0.99 if frame['targetBox'] == b else 0.01 for b in boxes]
        rows = pol.rescore_rows(self.frames, {}, oracle, source='controls')
        picked = [r for f, r in zip(self.frames, rows) if f['focusState'] == 'focused']
        self.assertTrue(all(r['band'] == HC for r in picked))
        self.assertTrue(all(b == 'no_pick' for b in self.by_state(rows, 'verified_no_focus')))

    def test_rescore_rejects_bad_probabilities(self):
        with self.assertRaisesRegex(ValueError, 'invalid_probability'):
            pol.rescore_rows(self.frames[:1], {}, lambda p, b: [1.5] * len(b), source='controls')

    def test_focused_class_uses_its_own_score(self):
        rows = pol.focused_class_rows(self.frames, self.detections)
        self.assertTrue(all(b == HC for b in self.by_state(rows, 'focused')))
        self.assertTrue(all(b == 'no_pick' for b in self.by_state(rows, 'verified_no_focus')))
        self.assertTrue(all(b == 'low_confidence' for b in self.by_state(rows, 'unknown')))
        weak = {k: [dict(d, score=0.3) if d['cls'] == 'focused' else d for d in v] for k, v in self.detections.items()}
        self.assertTrue(all(b == 'low_confidence' for b in self.by_state(pol.focused_class_rows(self.frames, weak), 'focused')))

    def test_selector_refit_round_trip(self):
        import comparative_focus604 as cf
        train = [f for f in self.frames if f['role'] == 'train']
        screens, skipped = pol.selector_screens(train, self.detections, self.class_names)
        self.assertGreater(len(screens), 4)
        self.assertEqual(skipped['unmatched'], 0)
        bundle = cf.fit_comparative_selector(screens, seed=604, epochs=5)
        rows = pol.selector_rows(self.frames, self.detections, self.class_names, pol.pack_selector(bundle), nested=False)
        reference = cf.predict_comparative_on_detections(bundle, self.frames, self.detections, self.class_names)
        self.assertEqual([r['box'] for r in rows],
                         [None if reference[f['id']]['focusBox'] is None else [round(float(v), 2) for v in reference[f['id']]['focusBox']]
                          for f in self.frames])
        self.assertTrue({r['band'] for r in rows} <= {HC, 'no_pick'})

    def test_detection_rows_are_checked(self):
        doc = fx.detections(self.frames[:1], dict(path='scripts/tvbench.py', sha256='0' * 64))
        doc['rows'][0]['detections'].append(dict(cls='focused', box=[1, 2, 3]))
        with self.assertRaisesRegex(ValueError, 'detection_fields'):
            pol.load_detections(doc)


if __name__ == '__main__':
    unittest.main()
