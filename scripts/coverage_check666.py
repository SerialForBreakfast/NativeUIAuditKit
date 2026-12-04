"""TRAIN666 coverage admission check for new synthetic data (gold-standard step 2).

Joe in chat, 2026-11-28: "Approve the coverage check and the motion slice".
Record: reports/work/user-approvals/train666-gold-standard-steps23-20261128.json.
Audit: reports/work/TRAIN666/data-gold-standard/README.md.

Rule: for each benchmark class, the 10th-90th percentile range of box area and of box aspect must be covered by at least
500 training boxes from at least 2 sources.
Operational definition of "covered" (this script):
- Use only `train` rows of the membership. Box area is w * h / (frame w * frame h); aspect is w / h in pixels.
- Split the benchmark 10th-90th percentile range of each measure into 3 bins of equal width in log space.
- Each bin needs at least 500 training boxes, and at least 2 sources that each give at least 50 boxes in that bin.
- If the benchmark range is narrower than a factor of 1.21 (nearly 1 value), check the band of +/-10 % around it.
- Area and aspect are checked separately. Classes with fewer than 20 benchmark boxes are reported, not checked.
The check passes when every bin of every checked class passes. A failed bin names the class, measure, range and counts,
so the next synthetic batch can target it. Read-only: it writes only the report given with --out.
Usage: coverage_check666.py --membership PATH [--benchmark PATH] [--out PATH]
"""
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import research_queue as q

BENCH = q.ROOT / 'reports/work/TRAIN666/h1-scoring-31layouts/manifest-31layouts.json'
BINS, MIN_BOXES, MIN_SOURCES, MIN_PER_SOURCE, MIN_BENCH, MIN_BAND = 3, 500, 2, 50, 20, 1.1


def source(group):
    """Return the data source of 1 membership group."""
    if group.startswith('px-'):
        return 'generator'
    if group.startswith('h2p_') or 'poster_grid' in group:
        return 'fixture-poster'
    if 'realapp' in group:
        return 'real'
    if group.startswith('programme'):
        return 'programme'
    return 'fixture-composition'


def measures(box, width, height):
    """Return (area fraction, pixel aspect) for an [x, y, w, h] pixel box, or None for an empty box."""
    w, h = float(box[2]), float(box[3])
    if w <= 0 or h <= 0:
        return None
    return w * h / (width * height), w / h


def pct(values, f):
    s = sorted(values)
    return s[int(f * (len(s) - 1))]


def bins(low, high, n=BINS):
    """Return n (low, high) bins of equal width in log space between low and high."""
    a, b = math.log(low), math.log(high)
    edges = [math.exp(a + (b - a) * i / n) for i in range(n + 1)]
    return list(zip(edges[:-1], edges[1:]))


def check(train_boxes, bench_boxes):
    """train_boxes: {class: [(area, aspect, source)]}; bench_boxes: {class: [(area, aspect)]}. Return the report."""
    classes, failures = {}, []
    for cl in sorted(bench_boxes):
        bench = bench_boxes[cl]
        if len(bench) < MIN_BENCH:
            classes[cl] = dict(benchmarkBoxes=len(bench), checked=False, reason=f'fewer than {MIN_BENCH} benchmark boxes')
            continue
        result = dict(benchmarkBoxes=len(bench), trainingBoxes=len(train_boxes.get(cl, [])), checked=True, measures={})
        for index, name in ((0, 'area'), (1, 'aspect')):
            values = [b[index] for b in bench]
            low, high = pct(values, .1), pct(values, .9)
            if high < low * MIN_BAND ** 2:  # Nearly 1 value (for example 1 tab-bar shape): check a band of +/-10 %.
                mid = math.sqrt(low * high); low, high = mid / MIN_BAND, mid * MIN_BAND
            rows = []
            for i, (lo, hi) in enumerate(bins(low, high)):
                last = i == BINS - 1
                inside = [t[2] for t in train_boxes.get(cl, []) if lo <= t[index] and (t[index] <= hi if last else t[index] < hi)]
                by_source = Counter(inside)
                sources = sorted(s for s, n in by_source.items() if n >= MIN_PER_SOURCE)
                ok = len(inside) >= MIN_BOXES and len(sources) >= MIN_SOURCES
                rows.append(dict(range=[lo, hi], boxes=len(inside), bySource=dict(by_source), qualifyingSources=sources, passed=ok))
                if not ok:
                    failures.append(dict(**{'class': cl}, measure=name, range=[lo, hi], boxes=len(inside), qualifyingSources=sources))
            result['measures'][name] = dict(benchmarkP10P90=[low, high], bins=rows, passed=all(r['passed'] for r in rows))
        result['passed'] = all(m['passed'] for m in result['measures'].values())
        classes[cl] = result
    return dict(passed=not failures, failures=failures, classes=classes)


def load_train(membership):
    out = defaultdict(list)
    for r in membership['rows']:
        if r['role'] != 'train':
            continue
        s = source(r['group'])
        for c in r['controls']:
            m = measures(c['bounds'], r['width'], r['height'])
            if m:
                out[c['class']].append((m[0], m[1], s))
    return out


def load_bench(manifest):
    out = defaultdict(list)
    for c in manifest['cases']:
        for o in q.load(q.ROOT / c['labels']['path'])['objects']:
            m = measures(o['box'], c['width'], c['height'])
            if m:
                out[o['class']].append(m)
    return out


def run(membership_path, bench_path=BENCH):
    membership = q.load(membership_path); bench = q.load(bench_path)
    q.require(not bench.get('sealed'), 'coverage_check666_sealed_benchmark_not_allowed')
    report = check(load_train(membership), load_bench(bench))
    report.update(version='train666-coverage-check-v1', membership=str(membership_path), membershipVersion=membership.get('membershipVersion'),
                  benchmark=str(bench_path), benchmarkSplit=bench.get('split'),
                  rule=dict(bins=BINS, minBoxesPerBin=MIN_BOXES, minSources=MIN_SOURCES, minBoxesPerSource=MIN_PER_SOURCE, minBenchmarkBoxes=MIN_BENCH, minBandFactor=MIN_BAND))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--membership', type=Path, required=True)
    parser.add_argument('--benchmark', type=Path, default=BENCH)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    report = run(args.membership, args.benchmark)
    if args.out:
        q.save(args.out, report, replace=True)
    print(json.dumps(dict(passed=report['passed'], failedBins=len(report['failures']),
                          classes={k: v.get('passed', 'not checked') for k, v in report['classes'].items()}), indent=1))
