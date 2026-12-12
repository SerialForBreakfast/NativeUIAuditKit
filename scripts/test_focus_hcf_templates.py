"""Focus and HCF templates: description contracts and real queue runs of all five arms on drawn fixtures.

Fixtures check the plumbing only. Scorecards from them say nothing about model accuracy.
"""
import copy
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import focus_hcf_templates as t
import focus_ring_cpu as frc
import hcf_fixture_frames as fx
import research_approval as approval

q = t.q


class TemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (q.ROOT / '.build').mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=q.ROOT / '.build', prefix='focus-hcf-templates-')
        cls.root = root = Path(cls.temp.name)
        frames_path, doc = fx.frames(root / 'frames', layouts=40)
        cls.frames = t.pin(frames_path)
        (root / 'detector.bin').write_bytes(b'stand-in detector identity; the fixture detections were not produced by it')
        q.save(root / 'detections.json', fx.detections(doc['frames'], t.pin(root / 'detector.bin')))
        frc.write_initialization(root / 'init.pt')
        for negatives in ('hard', 'plain'):
            frc.build_crops(doc['frames'], root / negatives, negatives)
        cls.log = root / 'ExperimentLog.md'
        cls.log.write_text('## FOCUSHCF-TEST-R1 fixture plumbing run\n')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.queue = Path(tempfile.mkdtemp(dir=self.root, prefix='queue-'))

    def description(self, arm, ident=None, **parameters):
        if arm in ('h3-arm-s', 'hardneg'):
            parameters.setdefault('allowAuthoredTraining', True)
        doc = dict(version=t.VERSION, id=ident or 'fx-' + arm, owner='test-NUIAK', arm=arm,
                   question='Does the arm run end to end on drawn fixtures?',
                   decision='Plumbing only: require a scorecard with every gate evaluated. No accuracy claim.',
                   frames=self.frames, evalRoles=['calibration', 'development'], parameters=parameters)
        extra = {
            'hcf-rules-model': dict(model=t.pin(self.root / 'init.pt')),
            'h3-arm-s': dict(detections=t.pin(self.root / 'detections.json')),
            'h3-arm-f': dict(detections=t.pin(self.root / 'detections.json')),
            'hardneg': dict(crops=t.pin(self.root / parameters.get('negatives', 'hard') / 'crops.json'),
                            initialization=t.pin(self.root / 'init.pt'), experimentLogRunId='FOCUSHCF-TEST-R1'),
        }
        return dict(doc, **extra.get(arm, {}))

    def run_arm(self, doc):
        with patch.object(q, 'EXPERIMENT_LOG', self.log):
            registered = t.register(doc, self.queue)
            jobs = [r['job'] for r in registered]
            for job in jobs:
                approval.approve(self.queue, job, 'test', 'Software qualification on drawn fixtures only.')
            result = []
            for _ in jobs:  # One pass runs jobs in directory order; a dependent job waits for the next pass.
                result += q.run(self.queue, max_jobs=len(jobs), lock=self.queue / 'test.lock', job_ids=jobs)
        self.assertEqual(sorted(result), sorted((job, 'complete') for job in jobs), self.failure_detail(jobs))
        card = q.load(self.queue / 'jobs' / jobs[-1] / 'attempts/1/out/scorecard.json')
        self.assertEqual(card['arm'], doc['arm'])
        self.assertFalse(card['modelAccepted'])
        self.assertEqual(len(card['gates']), 3)
        return card, jobs

    def failure_detail(self, jobs):
        detail = {}
        for job in jobs:
            out = self.queue / 'jobs' / job / 'attempts/1'
            for name in ('result.json', 'out/template-result.json'):
                if (out / name).is_file():
                    detail[f'{job}/{name}'] = q.load(out / name)
        return detail

    def test_catalog_has_five_arms(self):
        self.assertEqual([row['arm'] for row in t.catalog()], ['hcf-rules', 'hcf-rules-model', 'h3-arm-s', 'h3-arm-f', 'hardneg'])

    def test_every_arm_builds_valid_specs_without_writing(self):
        expected = {'hcf-rules': ['rules', 'score'], 'hcf-rules-model': ['rules', 'rescore', 'score'],
                    'h3-arm-s': ['selector-fit', 'selector-predict', 'score'], 'h3-arm-f': ['focused-decode', 'score'],
                    'hardneg': ['rules', 'train', 'rescore', 'score']}
        for arm, steps in expected.items():
            with self.subTest(arm=arm):
                specs = t.build(self.description(arm))
                self.assertEqual([s['id'] for s in specs], [f'fx-{arm}-{step}' for step in steps])
                self.assertTrue(all(s['authority'] == ('training' if s['jobKind'] == 'training' else 'diagnostic') for s in specs))
        self.assertFalse(any(self.queue.iterdir()))

    def test_invalid_descriptions(self):
        doc = self.description('hcf-rules')
        cases = [(dict(arm='other'), 'arm_unknown'), (dict(command='rm'), 'description_fields'),
                 (dict(parameters=dict(threshold=1)), 'parameters_fields'), (dict(parameters=dict(margin='wide')), 'parameter_type'),
                 (dict(evalRoles=['train']), 'eval_roles'), (dict(evalRoles=['sealed-test']), 'eval_roles'),
                 (dict(version='v0'), 'description_version')]
        for change, reason in cases:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                t.build(dict(doc, **change))
        hard = self.description('hardneg', negatives='plain')
        with self.assertRaisesRegex(ValueError, 'crops_negatives_mismatch'):
            t.build(dict(hard, crops=t.pin(self.root / 'hard' / 'crops.json')))

    def test_training_on_authored_frames_needs_the_development_flag(self):
        for arm in ('hardneg', 'h3-arm-s'):
            with self.subTest(arm=arm), self.assertRaisesRegex(ValueError, 'authored_frames_in_training'):
                t.build(self.description(arm, allowAuthoredTraining=False))

    def test_crop_role_must_match_its_frame(self):
        crops = q.load(self.root / 'hard' / 'crops.json')
        row = next(r for r in crops['rows'] if r['role'] == 'train')
        row['role'] = 'development'
        q.save(self.root / 'mismatch.json', crops, replace=True)
        doc = self.description('hardneg')
        with self.assertRaisesRegex(ValueError, 'crops_role_mismatch:' + row['id']):
            t.build(dict(doc, crops=t.pin(self.root / 'mismatch.json')))

    def test_changed_frames_block_build(self):
        doc = self.description('hcf-rules')
        with self.assertRaisesRegex(ValueError, 'input_changed'):
            t.build(dict(doc, frames=dict(doc['frames'], sha256='0' * 64)))

    def test_registration_is_idempotent_and_never_approves(self):
        doc = self.description('hcf-rules')
        first, second = t.register(doc, self.queue), t.register(doc, self.queue)
        self.assertEqual([r['sha256'] for r in first], [r['sha256'] for r in second])
        self.assertTrue(all(r['state'] == 'already_submitted' for r in second))
        self.assertFalse((self.queue / 'approved-additions.json').exists())
        with self.assertRaisesRegex(ValueError, 'registration_conflict'):
            t.register(dict(doc, parameters=dict(margin=0.3)), self.queue)

    def test_rules_arm_end_to_end(self):
        card, _ = self.run_arm(self.description('hcf-rules'))
        self.assertFalse(card['decisionEligible'])
        self.assertEqual(card['profileSources']['declaration'], card['stateCounts'] and sum(card['stateCounts'].values()))
        self.assertEqual(card['metrics']['noFocusFalseRate'], 0.0)
        self.assertEqual(card['profileGate']['hcPicksOnUnverified'], 0)

    def test_rules_plus_model_arm_end_to_end(self):
        self.run_arm(self.description('hcf-rules-model'))

    def test_h3_arm_s_end_to_end(self):
        _, jobs = self.run_arm(self.description('h3-arm-s', epochs=5))
        receipt = q.load(self.queue / 'jobs' / jobs[0] / 'attempts/1/out/model.json')
        self.assertFalse(receipt['modelAccepted'])
        self.assertTrue(receipt['developmentOnly'])
        self.assertGreater(receipt['trainScreens'], 0)

    def test_h3_arm_f_end_to_end(self):
        card, _ = self.run_arm(self.description('h3-arm-f'))
        self.assertEqual(card['metrics']['hcCorrectCoverage'], 1.0)

    def test_hardneg_arm_and_control_end_to_end(self):
        for negatives in ('hard', 'plain'):
            with self.subTest(negatives=negatives):
                _, jobs = self.run_arm(self.description('hardneg', ident='fx-hardneg-' + negatives, negatives=negatives, epochs=2))
                out = self.queue / 'jobs' / jobs[1] / 'attempts/1/out'
                self.assertTrue((out / 'coreml' / 'FocusRingDetector.mlpackage').is_dir())
                self.assertEqual(len(q.load(out / 'history.json')), 2)

    def test_training_needs_an_experiment_log_entry(self):
        doc = self.description('hardneg', ident='fx-hardneg-nolog', epochs=2)
        empty = self.root / 'EmptyLog.md'
        empty.write_text('')
        with patch.object(q, 'EXPERIMENT_LOG', empty), self.assertRaisesRegex(ValueError, 'experiment_log_missing'):
            t.register(doc, self.queue)


if __name__ == '__main__':
    unittest.main()
