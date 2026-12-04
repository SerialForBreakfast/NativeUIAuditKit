"""Unit tests for HCF670 Milestone 2 `tvbench.py` baseline driver, `resolveTVOSFocus`, and parity helpers."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from PIL import Image

import eval_hcf_baselines670 as eb
import nested_filter666 as nf
import research_queue as q
import tvbench


class EvalHcfBaselines670Test(unittest.TestCase):
    def _mock_cases(self, root: Path):
        cases = []
        for idx, (cid, fstate, tbox) in enumerate([
            ('c1', 'focused', [100.0, 100.0, 200.0, 100.0]),
            ('c2', 'known_no_focus', None),
        ]):
            img = root / f'{cid}.png'
            Image.new('RGB', (3840, 2160), (20, 30, 40)).save(img)
            img_sha = hashlib.sha256(img.read_bytes()).hexdigest()
            lbl = root / f'{cid}.label.json'
            lbl.write_text(json.dumps({
                'imageSHA256': img_sha,
                'complete': True,
                'objects': [
                    {'id': 'o0', 'class': 'button', 'box': [100, 100, 200, 100], 'visibility': 'visible', 'provenance': 'ax-draft'}
                ],
                'focus': {'state': fstate, 'box': tbox},
                'review': {'blinded': True, 'reviewer': 'Joe', 'status': 'accepted'},
            }))
            lbl_sha = hashlib.sha256(lbl.read_bytes()).hexdigest()
            rel_img = img.relative_to(q.ROOT).as_posix() if img.is_relative_to(q.ROOT) else str(img)
            rel_lbl = lbl.relative_to(q.ROOT).as_posix() if lbl.is_relative_to(q.ROOT) else str(lbl)
            cases.append({
                'id': cid,
                'app': 'com.apple.TVSettings' if idx == 0 else 'org.jellyfin.swiftfin',
                'appSlug': 'TVSettings' if idx == 0 else 'Swiftfin',
                'flow': f'flow-{cid}',
                'status': 'captured',
                'layoutId': f'l-{idx}',
                'captureSequence': f'seq-{idx}',
                'width': 3840,
                'height': 2160,
                'focusStyle': 'high_contrast',
                'profileEvidenceSHA256': 'a' * 64,
                'image': {'path': rel_img, 'sha256': img_sha},
                'labels': {'path': rel_lbl, 'sha256': lbl_sha},
            })
        return {
            'version': 'tvbench-hcf-v1',
            'classes': ['button', 'cell', 'textField', 'toggle', 'segmentedControl', 'pageControl', 'bar', 'dialog', 'picture', 'indicator'],
            'baseline': {'confidence': 0.25},
            'apps': [{'id': 'com.apple.TVSettings'}, {'id': 'org.jellyfin.swiftfin'}],
            'cases': cases,
        }

    def test_dedupe_union_preserves_primary_order_and_nested_filter_tuple(self):
        primary = [{'cls': 'secondaryButton', 'score': 0.9, 'box': [100, 100, 200, 100]}]
        secondary = [
            {'cls': 'secondaryButton', 'score': 0.99, 'box': [102, 102, 198, 98]},
            {'cls': 'secondaryButton', 'score': 0.80, 'box': [500, 500, 150, 80]},
        ]
        merged = eb.dedupe_union_detections(primary, secondary, iou_threshold=0.50)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]['box'], [100, 100, 200, 100])
        self.assertEqual(merged[1]['box'], [500, 500, 150, 80])

        is_foc = lambda item: tvbench._is_focusable_class(item['cls'] if isinstance(item, dict) else item, class_names=None)
        kept, removed = nf.drop_nested([{'cls': 'secondaryButton', 'box': [100, 100, 50, 50], 'score': 0.9}], is_foc)
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(removed), 0)

    def test_predict_focusring_forwards_class_names_and_scores_via_tvbench(self):
        with tempfile.TemporaryDirectory(dir=q.ROOT / '.build') as tmp:
            manifest = self._mock_cases(Path(tmp))
            cases = manifest['cases']
            dets = {
                'c1': [{'cls': 'cell', 'score': 0.8, 'box': [100.0, 100.0, 200.0, 100.0]}],
                'c2': [{'cls': 'cell', 'score': 0.8, 'box': [400.0, 400.0, 100.0, 100.0]}],
            }
            seen_kwargs = {}

            def fake_fr(cases_arg, dets_arg, **kwargs):
                seen_kwargs.update(kwargs)
                return {
                    'c1': {
                        'focusBox': [100.0, 100.0, 200.0, 100.0],
                        'maxProbability': 0.92,
                        'candidates': [{'box': [100.0, 100.0, 200.0, 100.0], 'probability': 0.92, 'disposition': 'scored'}],
                    },
                    'c2': {
                        'focusBox': [400.0, 400.0, 100.0, 100.0],
                        'maxProbability': 0.90,
                        'candidates': [{'box': [400.0, 400.0, 100.0, 100.0], 'probability': 0.90, 'disposition': 'scored'}],
                    },
                }

            pred_cases = eb._predict_focusring(
                cases, dets,
                pre_dedupe_fn=lambda c: {'hcf_proposer': [d['box'] for d in dets[c['id']]]},
                post_dedupe_fn=lambda c: [d['box'] for d in dets[c['id']]],
                focusring_model=Path('dummy.mlmodelc'),
                class_names=['button', 'cell'],
                score_fn=fake_fr,
            )
            self.assertEqual(seen_kwargs.get('class_names'), ['button', 'cell'])

            report = tvbench.score_hcf_manifest(manifest, {p['id']: p for p in pred_cases})
            ov = report['hcfMetrics']['overall']
            self.assertEqual(ov['hcPicksAll'], 2)
            self.assertEqual(ov['hcPicksCorrect'], 1)
            self.assertAlmostEqual(ov['hcPrecision'], 0.5)
            self.assertEqual(ov['noFocusFalsePicks'], 1)
            self.assertEqual(ov['noFocusStatus'], 'failed')
            self.assertTrue(report['independenceCheck']['allIndependent'])
            self.assertIn('scripts/tvbench.py', report['evaluatorCodeSHA256'])
            self.assertTrue(report['hcfMetrics']['perApp']['TVSettings']['lowStatisticalWeight'])

    def test_resolve_tvos_focus_wrapper(self):
        with tempfile.TemporaryDirectory(dir=q.ROOT / '.build') as tmp:
            manifest = self._mock_cases(Path(tmp))
            cases = manifest['cases']
            dets = {
                'c1': [{'cls': 'button', 'score': 0.9, 'box': [100.0, 100.0, 200.0, 100.0]}],
                'c2': [],
            }

            def fake_run(cmd, **kwargs):
                req = json.loads(kwargs['input'])
                obs = req['observations']
                out_obs = []
                for o in obs:
                    st = dict(o['state'], isFocused=True, focusScore=0.88)
                    out_obs.append(dict(o, state=st))
                return subprocess.CompletedProcess(
                    cmd, 0,
                    json.dumps({'version': 1, 'sha256': req['sha256'], 'policy': 'legacy-visual-heuristic-v1', 'milliseconds': 5.0, 'observations': out_obs}),
                    '',
                )

            dummy_bin = Path(tmp) / 'FocusFallbackTool'
            dummy_bin.write_text('#!/bin/sh\n')
            preds = eb.run_resolve_tvos_focus(
                cases, dets,
                pre_dedupe_fn=lambda c: {'det': [d['box'] for d in dets[c['id']]]},
                post_dedupe_fn=lambda c: [d['box'] for d in dets[c['id']]],
                binary=dummy_bin,
                run_fn=fake_run,
            )
            self.assertEqual(preds[0]['focusBox'], [100.0, 100.0, 200.0, 100.0])
            self.assertIsNone(preds[1]['focusBox'])

    def test_1080p_coordinate_parity_scaling(self):
        with tempfile.TemporaryDirectory(dir=q.ROOT / '.build') as tmp:
            manifest = self._mock_cases(Path(tmp))
            cases = manifest['cases']
            prop_4k = {
                'c1': {'candidates': [{'bounds': [100.0, 100.0, 200.0, 100.0], 'outer_contrast_min': 0.8, 'moat_contrast_min': 0.8, 'proposal_kind': 'ring'}]},
                'c2': {'candidates': []},
            }

            def fake_analyze(path, focus_style=None, profile_evidence_sha256=None):
                if 'c1' in path.name:
                    return {'candidates': [{'bounds': [50.0, 50.0, 100.0, 50.0], 'outer_contrast_min': 0.8, 'moat_contrast_min': 0.8, 'proposal_kind': 'ring'}]}
                return {'candidates': []}

            parity = eb.compute_1080p_parity(cases, prop_4k, analyze_fn=fake_analyze)
            self.assertEqual(parity['hitParityAgreement'], '1/1')
            self.assertEqual(parity['noFocusZeroCandidate1080p'], '1/1')
            self.assertAlmostEqual(parity['medianTop1IoUBetween4KAndRescaled1080p'], 1.0)


if __name__ == '__main__':
    unittest.main()
