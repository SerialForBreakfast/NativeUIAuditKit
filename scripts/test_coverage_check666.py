"""Offline tests for the TRAIN666 coverage admission check. Run: .venv-yolo/bin/python -B -m pytest -q scripts/test_coverage_check666.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coverage_check666 as cc  # noqa: E402

BENCH = {'cell': [(0.01 * (1 + i / 100), 2.0 + i / 25) for i in range(100)]}


def spread(n, source, area=(0.01, 0.02), aspect=(2.0, 6.0)):
    return [(area[0] + (area[1] - area[0]) * i / n, aspect[0] + (aspect[1] - aspect[0]) * i / n, source) for i in range(n)]


def test_two_sources_across_the_range_pass():
    report = cc.check({'cell': spread(3000, 'generator') + spread(3000, 'fixture-composition')}, BENCH)
    assert report['passed'] and report['failures'] == []


def test_one_source_fails_every_bin():
    report = cc.check({'cell': spread(3000, 'generator')}, BENCH)
    assert not report['passed'] and len(report['failures']) == 6
    assert all(f['qualifyingSources'] == ['generator'] for f in report['failures'])


def test_boxes_at_one_end_do_not_cover_the_range():
    narrow = spread(2000, 'generator', area=(0.010, 0.011), aspect=(2.0, 2.2)) + spread(2000, 'real', area=(0.010, 0.011), aspect=(2.0, 2.2))
    report = cc.check({'cell': narrow}, BENCH)
    assert not report['passed'] and {f['measure'] for f in report['failures']} == {'area', 'aspect'}


def test_a_source_below_50_boxes_does_not_count():
    report = cc.check({'cell': spread(3000, 'generator') + spread(60, 'real')}, BENCH)
    assert not report['passed']  # 60 real boxes over 3 bins give 20 per bin, below 50.


def test_small_benchmark_class_is_reported_not_checked():
    report = cc.check({}, {'bar': [(0.01, 13.0)] * 5})
    assert report['passed'] and report['classes']['bar']['checked'] is False


def test_missing_class_fails():
    report = cc.check({}, BENCH)
    assert not report['passed'] and all(f['boxes'] == 0 for f in report['failures'])


def test_measures_use_pixels():
    assert cc.measures([0, 0, 384, 216], 3840, 2160) == (0.01, 384 / 216)
    assert cc.measures([0, 0, 0, 10], 100, 100) is None


def test_bins_span_the_range():
    b = cc.bins(0.01, 1.0)
    assert len(b) == 3 and abs(b[0][0] - 0.01) < 1e-12 and abs(b[-1][1] - 1.0) < 1e-12 and abs(b[1][0] - 0.01 ** (2 / 3)) < 1e-12


def test_single_value_benchmark_uses_a_band():
    report = cc.check({'bar': spread(3000, 'generator', area=(0.06, 0.14), aspect=(12.5, 14.0)) + spread(3000, 'real', area=(0.06, 0.14), aspect=(12.5, 14.0))},
                      {'bar': [(0.06 + i / 1000, 13.24) for i in range(80)]})
    low, high = report['classes']['bar']['measures']['aspect']['benchmarkP10P90']
    assert abs(low - 13.24 / 1.1) < 1e-9 and abs(high - 13.24 * 1.1) < 1e-9
