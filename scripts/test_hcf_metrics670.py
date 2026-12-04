"""Tests for HCF metrics math, two-sided 95% CIs, per-app breakdowns, and 4-stage attribution (`hcf_metrics670.py`)."""
import unittest

import hcf_metrics670 as hm


class HCFMetricsTests(unittest.TestCase):
    def test_clopper_pearson_exact_upper_bounds_and_two_sided_ci(self):
        ub10 = hm.clopper_pearson_upper(0, 10, 0.05)
        self.assertAlmostEqual(ub10, 0.258865, places=4)
        ub149 = hm.clopper_pearson_upper(0, 149, 0.05)
        self.assertLess(ub149, 0.02)

        ci_26_36 = hm.clopper_pearson_ci(26, 36, 0.05)
        self.assertAlmostEqual(ci_26_36[0], 0.5481, places=3)
        self.assertAlmostEqual(ci_26_36[1], 0.8580, places=3)

        self.assertEqual(hm.clopper_pearson_ci(0, 3, 0.05)[0], 0.0)
        self.assertEqual(hm.clopper_pearson_ci(3, 3, 0.05)[1], 1.0)

    def test_precision_includes_no_focus_picks_and_no_focus_failure_status(self):
        records = []
        # 20 focused cases across 2 apps (10 layouts in Swiftfin, 2 in HeadBoard)
        for i in range(20):
            app_slug = 'Swiftfin' if i < 18 else 'HeadBoard'
            records.append(dict(
                appSlug=app_slug,
                layoutId=f'l{i % 10}' if i < 18 else f'hb{i}',
                captureSequence=f'seq{i}',
                width=1920, height=1080, focusState='focused',
                targetBox=[100, 100, 200, 120],
                preDedupeBySource={'ring': [[100, 100, 200, 120]] if i < 19 else []},
                postDedupeCandidates=[[100, 100, 200, 120]] if i < 18 else [],
                top1Box=[100, 100, 200, 120] if i < 18 else None,
                band='high_confidence_focused' if i < 17 else 'low_confidence_candidate',
                selectedBox=[100, 100, 200, 120] if i < 17 else None,
            ))
        # 2 verified_no_focus: 1 safe stop, 1 false HC pick
        records.append(dict(
            appSlug='Swiftfin', layoutId='nf0', captureSequence='seq20', width=1920, height=1080,
            focusState='verified_no_focus', band='verified_no_focus', selectedBox=None,
        ))
        records.append(dict(
            appSlug='Swiftfin', layoutId='nf1', captureSequence='seq21', width=1920, height=1080,
            focusState='verified_no_focus', band='high_confidence_focused', selectedBox=[50, 50, 100, 80],
        ))
        res = hm.evaluate_hcf_records(records)
        self.assertFalse(res['verdictEligible'])  # 12 < 30 layouts
        self.assertEqual(res['hcPicksCorrect'], 17)
        self.assertEqual(res['hcPicksAll'], 18)  # 17 focused + 1 no_focus false pick
        self.assertAlmostEqual(res['hcPrecision'], 17 / 18, places=4)
        self.assertEqual(len(res['hcPrecisionCI95']), 2)
        self.assertAlmostEqual(res['hcCoverage'], 17 / 20, places=4)  # 85.0% < 90%
        self.assertTrue(res['misses90Gate'])
        self.assertEqual(res['noFocusStatus'], 'failed')
        self.assertFalse(res['noFocusTarget2PctVerified'])
        self.assertEqual(res['stageAttribution']['preDedupeRecallBySource'], {'ring': '19/20'})
        self.assertEqual(res['stageAttribution']['postDedupeRetention'], '18/20')
        self.assertEqual(res['stageAttribution']['conditionalTop1Ranking'], '18/18')

        by_app = hm.evaluate_hcf_by_app(records)
        self.assertTrue(by_app['perApp']['HeadBoard']['lowStatisticalWeight'])
        self.assertFalse(by_app['perApp']['Swiftfin']['lowStatisticalWeight'])


if __name__ == '__main__':
    unittest.main()
