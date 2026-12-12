"""CPU FocusRing retrain: crop membership rules, a short fixed-last fit and the Core ML package contract."""
import tempfile
from pathlib import Path
import unittest

import focus_ring_cpu as frc
import hcf_fixture_frames as fx
import research_queue as q


class FocusRingCpuTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (q.ROOT / '.build').mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=q.ROOT / '.build', prefix='focus-ring-cpu-')
        cls.root = Path(cls.temp.name)
        _, doc = fx.frames(cls.root / 'frames', layouts=24)
        cls.frames = doc['frames']
        cls.crops = frc.build_crops(cls.frames, cls.root / 'hard', 'hard')
        frc.write_initialization(cls.root / 'init.pt')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_crop_membership(self):
        rows = frc.validate_crops(self.crops)
        by_frame = {f['id']: f for f in self.frames}
        self.assertTrue(all(by_frame[r['frame']]['focusState'] in ('focused', 'verified_no_focus') for r in rows))
        self.assertTrue(all(by_frame[r['frame']]['role'] != 'sealed-test' for r in rows))
        self.assertEqual({r['family'] for r in rows if r['label'] == 1}, {'positive'})
        self.assertEqual({r['family'] for r in rows if r['label'] == 0}, {'unfocused-control', 'plain'})
        pixels = {}
        for r in rows:
            pixels.setdefault(r['sha256'], set()).add((r['label'], r['role']))
        self.assertTrue(all(len(uses) == 1 for uses in pixels.values()))

    def test_control_arm_has_only_background_negatives(self):
        doc = frc.build_crops(self.frames, self.root / 'plain', 'plain')
        self.assertEqual({r['family'] for r in doc['rows']}, {'positive', 'plain'})
        positives = lambda rows: sorted(r['sha256'] for r in rows if r['label'] == 1)
        self.assertEqual(positives(doc['rows']), positives(self.crops['rows']))

    def test_short_fit_then_core_ml_export(self):
        import coremltools as ct
        out = self.root / 'run'
        report = frc.train(self.root / 'hard' / 'crops.json', self.root / 'init.pt', out, epochs=2, seed=371, threads=2)
        self.assertNotEqual(report['weightsSHA256'], q.digest(self.root / 'init.pt'))
        self.assertEqual([h['epoch'] for h in q.load(out / 'history.json')], [1, 2])
        self.assertFalse(report['modelAccepted'])
        reference = [r for r in self.crops['rows'] if r['role'] == 'development'][:2]
        export = frc.export(out / 'final.pt', out / 'coreml', 'test', reference)
        self.assertEqual(export['sizeGateExitCode'], 0)
        self.assertFalse(export['coremlPredictionChecked'])
        self.assertEqual(len(export['torchReferences']), 2)
        spec = ct.models.MLModel(str(out / 'coreml' / 'FocusRingDetector.mlpackage'), skip_model_load=True).get_spec()
        self.assertEqual([i.name for i in spec.description.input], ['image'])
        self.assertEqual(sorted(o.name for o in spec.description.output), ['confidence', 'is_focused_prob'])
        metadata = spec.description.metadata.userDefined
        self.assertEqual(metadata['checkpointSHA256'], report['weightsSHA256'])
        self.assertEqual(metadata['releaseEligible'], 'false')
        probabilities = frc.probability_fn(out / 'final.pt')(q.local_path(q.ROOT, self.frames[0]['image']['path']),
                                                            [c['box'] for c in self.frames[0]['controls']])
        self.assertTrue(all(0 <= p <= 1 for p in probabilities))

    def test_epoch_cap(self):
        with self.assertRaisesRegex(ValueError, 'cpu_epochs'):
            frc.train(self.root / 'hard' / 'crops.json', self.root / 'init.pt', self.root / 'capped', epochs=31)


if __name__ == '__main__':
    unittest.main()
