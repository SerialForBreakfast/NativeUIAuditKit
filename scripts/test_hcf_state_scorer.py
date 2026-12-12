"""HCF four-state scorer: TTR gates, clustered bootstrap and protocol guards. Synthetic rows; no accuracy claim."""
import copy
import unittest

import hcf_state_scorer as s

HASH = 'a' * 64


def frame(ident, state, layout, box=(100, 100, 200, 100), style='high_contrast', app='app-a', seed=1,
          profile_source='capture', authored=False):
    return dict(id=ident, image=dict(path='unused.png', sha256=HASH), width=1920, height=1080, focusState=state,
                targetBox=list(box) if state == 'focused' else None, visibility='visible' if state == 'focused' else None,
                controls=[], layoutId=layout, layoutFamily=layout.split('/')[0], seed=seed, app=app, resolution='1080p',
                role='development', focusStyle=style, profileEvidenceSHA256=HASH, profileSource=profile_source,
                authored=authored, source='test')


def pick(f, box=None, band=s.HC):
    return dict(id=f['id'], band=band, box=list(box or f['targetBox'] or (10, 10, 50, 50)), score=0.99)


def corpus(layouts=40, per_layout=2):
    frames = []
    for n in range(layouts):
        for k in range(per_layout):
            frames.append(frame(f'f{n}-{k}', 'focused' if (n + k) % 3 else 'verified_no_focus', f'fam{n}/1'))
    return frames


def perfect(frames):
    return {f['id']: pick(f) if f['focusState'] == 'focused' else dict(id=f['id'], band='no_pick', box=None, score=None)
            for f in frames}


class ScoreTests(unittest.TestCase):
    def setUp(self):
        self.gates = s.load_gates()

    def test_perfect_policy_on_few_frames_stays_provisional(self):
        # 27 no-focus frames with no errors: the bootstrap upper bound is 0, the exact bound is about 0.105.
        frames = corpus()
        card = s.score(frames, perfect(frames), self.gates)
        self.assertEqual(card['verdict'], 'provisional')
        self.assertTrue(card['decisionEligible'])
        gate = {g['id']: g for g in card['gates']}['no-focus-false-picks']
        self.assertEqual((gate['value'], gate['bootstrapBound'], gate['verdict']), (0.0, 0.0, 'provisional_pass'))
        self.assertGreater(gate['exactBound'], 0.02)
        self.assertEqual(card['bootstrap']['clusters'], 40)

    def test_perfect_policy_passes_once_counts_support_the_gates(self):
        # 160 no-focus frames with no errors: the exact one-sided bound is under 2% (149 is the protocol minimum).
        frames = corpus(layouts=160, per_layout=3)
        card = s.score(frames, perfect(frames), self.gates)
        self.assertEqual(card['stateCounts']['verified_no_focus'], 160)
        self.assertEqual([g['verdict'] for g in card['gates']], ['pass', 'pass', 'pass'])
        self.assertEqual(card['verdict'], 'pass')

    def test_declared_or_authored_profiles_are_never_decision_evidence(self):
        for change in (dict(profile_source='declaration'), dict(profile_source='authored', authored=True), dict(authored=True)):
            with self.subTest(**change):
                frames = corpus(layouts=160, per_layout=3)
                frames[0] = frame(frames[0]['id'], frames[0]['focusState'], frames[0]['layoutId'], **change)
                card = s.score(frames, perfect(frames), self.gates)
                self.assertFalse(card['decisionEligible'])
                self.assertEqual(card['verdict'], 'provisional')

    def test_scorecard_carries_gate_status_and_per_seed_table(self):
        frames = [dict(f, seed=n % 2) for n, f in enumerate(corpus())]
        card = s.score(frames, perfect(frames), self.gates)
        self.assertEqual(card['gatesStatus'], self.gates['status'])
        self.assertEqual(sorted(card['perSeed']), ['0', '1'])
        self.assertEqual(sum(row['frames'] for row in card['perSeed'].values()), len(frames))

    def test_no_focus_false_picks_fail_precision_and_false_pick_gates(self):
        frames = corpus()
        rows = {f['id']: pick(f) for f in frames}
        card = s.score(frames, rows, self.gates)
        verdicts = {g['id']: g['verdict'] for g in card['gates']}
        self.assertEqual(card['verdict'], 'fail')
        self.assertEqual(verdicts['no-focus-false-picks'], 'fail')
        self.assertEqual(verdicts['hcf-precision'], 'fail')
        self.assertEqual(verdicts['ttr-correct-picks'], 'provisional_pass')
        self.assertEqual(card['counts']['noFocusPick'], card['counts']['noFocus'])

    def test_wrong_box_is_a_gated_pick_but_not_correct(self):
        frames = [frame(f'f{n}', 'focused', f'fam{n}/1') for n in range(30)]
        rows = {f['id']: pick(f, box=(900, 900, 100, 100)) for f in frames}
        card = s.score(frames, rows, self.gates)
        self.assertEqual(card['metrics']['hcPrecision'], 0.0)
        self.assertEqual(card['counts']['gatedPick'], 30)

    def test_too_few_layouts_is_provisional_not_pass(self):
        frames = corpus(layouts=10)
        rows = {f['id']: pick(f) if f['focusState'] == 'focused' else dict(id=f['id'], band='no_pick', box=None, score=None)
                for f in frames}
        card = s.score(frames, rows, self.gates)
        self.assertFalse(card['decisionEligible'])
        self.assertEqual(card['verdict'], 'provisional')
        self.assertTrue(all(g['verdict'] == 'provisional_pass' for g in card['gates']))

    def test_pick_on_unverified_profile_fails_the_arm(self):
        frames = corpus()
        frames[0] = frame(frames[0]['id'], 'focused', frames[0]['layoutId'], style='standard')
        rows = {f['id']: pick(f) if f['focusState'] == 'focused' else dict(id=f['id'], band='no_pick', box=None, score=None)
                for f in frames}
        card = s.score(frames, rows, self.gates)
        self.assertEqual(card['profileGate'], dict(unverifiedFrames=1, hcPicksOnUnverified=1))
        self.assertEqual(card['verdict'], 'fail')

    def test_obscured_and_unknown_stay_out_of_the_gates(self):
        frames = corpus() + [frame('obscured', 'focused_cue_obscured', 'x/1'), frame('unknown', 'unknown', 'y/1')]
        rows = {f['id']: pick(f) if f['focusState'] != 'verified_no_focus' else dict(id=f['id'], band='no_pick', box=None, score=None)
                for f in frames}
        card = s.score(frames, rows, self.gates)
        self.assertEqual(card['verdict'], 'provisional')
        self.assertNotIn('fail', [g['verdict'] for g in card['gates']])
        self.assertEqual(card['slices']['unknown']['hcPicks'], 1)
        self.assertEqual(card['slices']['focused_cue_obscured']['hcPicks'], 1)

    def test_low_confidence_is_never_a_pick(self):
        f = frame('f', 'verified_no_focus', 'a/1')
        self.assertEqual(s.frame_outcome(f, pick(f, band='low_confidence'))['noFocusPick'], 0)


class BootstrapTests(unittest.TestCase):
    def test_clusters_resample_together(self):
        # Two layouts: one always right (10 frames), one always wrong (10 frames). Cluster resampling can only
        # produce 0, 0.5 or 1; frame resampling would produce many intermediate values.
        outcomes = [dict(correct=int(i < 10), gatedPick=1, focusedPick=1, focused=1, noFocusPick=0, noFocus=0) for i in range(20)]
        clusters = ['good'] * 10 + ['bad'] * 10
        result = s.clustered_bootstrap(outcomes, clusters, iterations=500, seed=1)
        metric = result['metrics']['hcPrecision']
        self.assertEqual(result['clusters'], 2)
        self.assertEqual(metric['interval'], [0.0, 1.0])
        self.assertIsNone(result['metrics']['noFocusFalseRate'])

    def test_bootstrap_is_seeded(self):
        frames = corpus()
        outcomes = [s.frame_outcome(f, pick(f)) for f in frames]
        clusters = [f['layoutId'] for f in frames]
        self.assertEqual(s.clustered_bootstrap(outcomes, clusters, 200, seed=3), s.clustered_bootstrap(outcomes, clusters, 200, seed=3))


class ContractTests(unittest.TestCase):
    def test_prediction_membership_must_match(self):
        frames = corpus(layouts=2)
        doc = dict(version=s.PREDICTIONS, rows=[pick(f) for f in frames[:-1]])
        with self.assertRaisesRegex(ValueError, 'prediction_membership'):
            s.validate_predictions(doc, frames)

    def test_pick_needs_a_box(self):
        frames = corpus(layouts=1, per_layout=1)
        doc = dict(version=s.PREDICTIONS, rows=[dict(id=frames[0]['id'], band=s.HC, box=None, score=1.0)])
        with self.assertRaisesRegex(ValueError, 'prediction_pick_box'):
            s.validate_predictions(doc, frames)

    def test_gate_definitions_are_checked(self):
        gates = copy.deepcopy(s.load_gates())
        self.assertEqual([g['threshold'] for g in gates['gates']], [0.95, 0.98, 0.02])
        gates['gates'][0]['metric'] = 'accuracy'
        with self.assertRaisesRegex(ValueError, 'gate_definition'):
            s.check_gates(gates)


if __name__ == '__main__':
    unittest.main()
