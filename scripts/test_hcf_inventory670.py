"""Tests for read-only HCF371 inventory (`hcf_inventory670.py`)."""
import json
import tempfile
import unittest
from pathlib import Path

import hcf_inventory670 as hi
import research_queue as q


class HCFInventoryTests(unittest.TestCase):
    def test_audit_hcf371_separates_verified_profiles_and_no_focus(self):
        with tempfile.TemporaryDirectory(dir=q.ROOT / '.build', prefix='hcf-inv-') as tmp:
            root = Path(tmp)
            cap_dir = root / 'hcf402-factor-diamond-decoration'
            cap_dir.mkdir(parents=True)
            frames = [
                {
                    'id': 'f0',
                    'case': 'case-0',
                    'profile': 'hcf',
                    'focus': 'item-0',
                    'profileReceipt': {'receipt': {'hcf': {'status': 'completed', 'desiredVerified': True, 'requested': 'hcf', 'observed': 'hcf'}}},
                    'before': {
                        'device': {'screen_bounds': [0, 0, 1920, 1080], 'screen_scale': 2},
                        'scene': {'elements': [{'element_id': 'item-0', 'is_focused': True, 'pixel_bounds': [10, 10, 100, 50], 'rendered_body_geometry': {'visible_pixel_bounds': [12, 12, 96, 46]}}]},
                    },
                },
                {
                    'id': 'f1',
                    'case': 'case-nofocus',
                    'profile': 'hcf',
                    'focus': None,
                    'profileReceipt': {'receipt': {'hcf': {'status': 'completed', 'desiredVerified': True, 'requested': 'hcf', 'observed': 'hcf'}}},
                    'before': {
                        'device': {'screen_bounds': [0, 0, 1920, 1080], 'screen_scale': 2},
                        'scene': {'elements': [{'element_id': 'item-0', 'is_focused': False, 'pixel_bounds': [10, 10, 100, 50]}]},
                    },
                },
                {
                    'id': 'f2',
                    'case': 'case-std',
                    'profile': 'standard',
                    'focus': 'item-0',
                    'profileReceipt': {'receipt': {'hcf': {'status': 'completed', 'desiredVerified': True, 'requested': 'standard', 'observed': 'standard'}}},
                    'before': {
                        'device': {'screen_bounds': [0, 0, 1920, 1080], 'screen_scale': 2},
                        'scene': {'elements': [{'element_id': 'item-0', 'is_focused': True, 'pixel_bounds': [10, 10, 100, 50]}]},
                    },
                },
            ]
            (cap_dir / 'capture.json').write_text(json.dumps({
                'complete': True, 'cleanup': True, 'role': 'development', 'trainingEligible': False,
                'group': 'diamond-grp', 'frames': frames,
            }))
            inv = hi.audit_hcf371(root)
            self.assertEqual(inv['totals']['captures'], 1)
            self.assertEqual(inv['totals']['frames'], 3)
            self.assertEqual(inv['totals']['verifiedHCFFrames'], 2)
            self.assertEqual(inv['totals']['verifiedHCFNoFocusFrames'], 1)
            self.assertEqual(inv['totals']['verifiedHCFWithRenderedBody'], 2)
            self.assertEqual(inv['uniqueHCFGroups'], 2)
            self.assertEqual(inv['uniqueNoFocusHCFGroups'], 1)
            self.assertEqual(inv['byResolution'], {'3840x2160': 3})
            self.assertEqual(inv['decorativeFamilies'], ['diamond-grp'])


if __name__ == '__main__':
    unittest.main()
