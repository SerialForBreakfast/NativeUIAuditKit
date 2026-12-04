"""Unit tests for HCF670 Milestone 2 Step 1 dataset freeze."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

import freeze_tvbench_hcf670 as frz


def _build_mock_review_pack(root: Path, include_pending=False, missing_focus_box=False):
    review_dir = root / 'review-pack'
    capture_dir = root / 'capture'
    for sub in ('drafts', 'labels', 'metadata'):
        (review_dir / sub).mkdir(parents=True)
    capture_dir.mkdir(parents=True)

    profile_sha = 'a' * 64
    restoration_path = root / 'profile-restoration.json'
    restoration_path.write_text(json.dumps({
        'restoredVerified': True,
        'restoredObserved': 'standard',
        'profileEvidenceSHA256': profile_sha,
    }))

    cases = []
    for cid, app, slug, focus_state, box, status in [
        ('app-a-00', 'com.apple.TVSettings', 'TVSettings', 'focused', [10, 20, 100, 40], 'pending' if include_pending else 'accepted'),
        ('app-b-00', 'org.jellyfin.swiftfin', 'Swiftfin', 'known_no_focus', None, 'accepted'),
    ]:
        img_path = capture_dir / f'{cid}.png'
        Image.new('RGB', (320, 180), (15, 25, 35)).save(img_path)
        sha = hashlib.sha256(img_path.read_bytes()).hexdigest()
        cases.append({
            'id': cid,
            'app': app,
            'appSlug': slug,
            'layoutFamily': f'fam-{cid}',
            'captureSequence': f'seq-{cid}',
            'screenID': cid,
            'width': 320,
            'height': 180,
            'sha256': sha,
            'image': str(img_path),
            'focusStyle': 'high_contrast',
            'profileEvidenceSHA256': profile_sha,
        })
        (review_dir / 'metadata' / f'{cid}.json').write_text(json.dumps({
            'focusStyle': 'high_contrast',
            'profileEvidenceSHA256': profile_sha,
            'beforeAfterPairIDs': [cid],
        }))
        (review_dir / 'labels' / f'{cid}.json').write_text(json.dumps({
            'imageSHA256': sha,
            'complete': True,
            'objects': [
                {'id': 'ax-000', 'class': 'button', 'box': [10, 20, 100, 40], 'visibility': 'visible', 'provenance': 'ax-draft'}
            ],
            'focus': {'state': focus_state, 'box': None if (missing_focus_box and focus_state == 'focused') else box},
            'review': {'blinded': True, 'reviewer': 'Joe', 'status': status},
        }))

    (review_dir / 'cases.json').write_text(json.dumps({
        'version': 'tvbench-ax-review-v1',
        'focusStyle': 'high_contrast',
        'profileEvidenceSHA256': profile_sha,
        'cases': cases,
    }))
    return review_dir, restoration_path


class FreezeTvbenchHcf670Test(unittest.TestCase):
    def test_freeze_happy_path_maps_no_focus_and_prevents_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            review_dir, rest_path = _build_mock_review_pack(tmp_path)
            out_dir = tmp_path / 'tvbench-hcf-v1'
            manifest = frz.freeze_tvbench_hcf(review_dir=review_dir, restoration_path=rest_path, out_dir=out_dir)

            self.assertEqual(manifest['totalCases'], 2)
            self.assertEqual(manifest['focusedScreens'], 1)
            self.assertEqual(manifest['verifiedNoFocusScreens'], 1)
            self.assertEqual(manifest['apps'], {'Swiftfin': 1, 'TVSettings': 1})
            self.assertEqual([c['focusState'] for c in manifest['cases']], ['focused', 'verified_no_focus'])
            self.assertTrue((out_dir / 'approval-record.json').is_file())
            self.assertTrue((out_dir / 'images/app-a-00.png').is_file())

            with self.assertRaisesRegex(ValueError, 'tvbench_hcf_exists'):
                frz.freeze_tvbench_hcf(review_dir=review_dir, restoration_path=rest_path, out_dir=out_dir)

            tv = frz.write_tvbench_manifest(dataset_dir=out_dir)
            self.assertEqual(len(tv['cases']), 2)
            self.assertEqual(tv['uniqueCaptureSequences'], 2)
            self.assertIn('labels', tv['cases'][0])

    def test_freeze_rejects_pending_or_missing_focus_box(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            r1, p1 = _build_mock_review_pack(tmp_path / 't1', include_pending=True)
            with self.assertRaisesRegex(ValueError, 'label_not_accepted'):
                frz.freeze_tvbench_hcf(review_dir=r1, restoration_path=p1, out_dir=tmp_path / 'out1')

            r2, p2 = _build_mock_review_pack(tmp_path / 't2', missing_focus_box=True)
            with self.assertRaisesRegex(ValueError, 'invalid_focus_box'):
                frz.freeze_tvbench_hcf(review_dir=r2, restoration_path=p2, out_dir=tmp_path / 'out2')


if __name__ == '__main__':
    unittest.main()
