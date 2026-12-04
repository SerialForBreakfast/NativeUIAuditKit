"""HCF670 Step 3: Exact HCF benchmark metrics, Clopper-Pearson bounds, and 4-stage attribution."""
import math

import research_queue as q


def clopper_pearson_upper(k, n, alpha=0.05):
    """Exact one-sided (1 - alpha) binomial upper confidence bound for k errors in n trials."""
    q.require(n > 0 and 0 <= k <= n, 'invalid_binomial_counts')
    if k == n:
        return 1.0
    if k == 0:
        return 1.0 - (alpha ** (1.0 / float(n)))

    def cdf(p):
        total = 0.0
        for i in range(k + 1):
            total += math.comb(n, i) * (p ** i) * ((1.0 - p) ** (n - i))
        return total

    lo, hi = float(k) / float(n), 1.0
    for _ in range(64):
        mid = 0.5 * (lo + hi)
        if cdf(mid) > alpha:
            lo = mid
        else:
            hi = mid
    return hi


def clopper_pearson_lower(k, n, alpha=0.05):
    """Exact one-sided (1 - alpha) binomial lower confidence bound for k successes in n trials."""
    q.require(n > 0 and 0 <= k <= n, 'invalid_binomial_counts')
    if k == 0:
        return 0.0
    if k == n:
        return alpha ** (1.0 / float(n))

    def sf(p):
        total = 0.0
        for i in range(k, n + 1):
            total += math.comb(n, i) * (p ** i) * ((1.0 - p) ** (n - i))
        return total

    lo, hi = 0.0, float(k) / float(n)
    for _ in range(64):
        mid = 0.5 * (lo + hi)
        if sf(mid) > alpha:
            hi = mid
        else:
            lo = mid
    return lo


def clopper_pearson_ci(k, n, alpha=0.05):
    """Exact two-sided (1 - alpha) Clopper-Pearson confidence interval [lo, hi]."""
    if n <= 0:
        return None
    half = alpha * 0.5
    return [
        round(clopper_pearson_lower(k, n, alpha=half), 4),
        round(clopper_pearson_upper(k, n, alpha=half), 4),
    ]


def clip_box_to_image(box, width, height):
    """Clip [x, y, w, h] to [0, width] x [0, height] before IoU."""
    x1 = max(0.0, float(box[0]))
    y1 = max(0.0, float(box[1]))
    x2 = min(float(width), float(box[0]) + float(box[2]))
    y2 = min(float(height), float(box[1]) + float(box[3]))
    return [x1, y1, max(0.0, x2 - x1), max(0.0, y2 - y1)]


def box_iou(a, b):
    ax1, ay1, aw, ah = a
    bx1, by1, bw, bh = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax1 + aw, bx1 + bw), min(ay1 + ah, by1 + bh)
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = aw * ah + bw * bh - inter
    return inter / union if union > 0.0 else 0.0


def evaluate_hcf_records(records, min_independent_layouts=30, iou_threshold=0.50):
    """Score HCF predictions with explicit denominators, 95% CIs, 4-stage attribution, and layout guard."""
    layouts = {r['layoutId'] for r in records if r.get('layoutId')}
    sequences = {r.get('captureSequence') or r.get('layoutId') for r in records if (r.get('captureSequence') or r.get('layoutId'))}
    verdict_eligible = len(layouts) >= min_independent_layouts

    focused_rows = [r for r in records if r.get('focusState') == 'focused']
    no_focus_rows = [r for r in records if r.get('focusState') in ('verified_no_focus', 'known_no_focus', 'no_focus')]

    hc_picks_all = 0
    hc_picks_correct = 0
    focused_with_hc_pick = 0
    focused_with_correct_hc_pick = 0
    no_focus_hc_picks = 0

    pre_dedupe_hits = {}
    post_dedupe_hits = 0
    ranking_hits = 0

    for row in focused_rows:
        w, h = float(row['width']), float(row['height'])
        target = clip_box_to_image(row['targetBox'], w, h)
        for src, cands in (row.get('preDedupeBySource') or {}).items():
            hit = any(box_iou(clip_box_to_image(c, w, h), target) >= iou_threshold for c in cands)
            pre_dedupe_hits.setdefault(src, [0, 0])
            pre_dedupe_hits[src][0] += int(hit)
            pre_dedupe_hits[src][1] += 1

        post_cands = row.get('postDedupeCandidates') or []
        post_hit = any(box_iou(clip_box_to_image(c, w, h), target) >= iou_threshold for c in post_cands)
        post_dedupe_hits += int(post_hit)

        top1 = row.get('top1Box')
        if post_hit and top1 is not None and box_iou(clip_box_to_image(top1, w, h), target) >= iou_threshold:
            ranking_hits += 1

        if row.get('band') == 'high_confidence_focused' and row.get('selectedBox') is not None:
            hc_picks_all += 1
            focused_with_hc_pick += 1
            if box_iou(clip_box_to_image(row['selectedBox'], w, h), target) >= iou_threshold:
                hc_picks_correct += 1
                focused_with_correct_hc_pick += 1

    for row in no_focus_rows:
        if row.get('band') == 'high_confidence_focused' and row.get('selectedBox') is not None:
            hc_picks_all += 1
            no_focus_hc_picks += 1

    n_foc = len(focused_rows)
    n_nofoc = len(no_focus_rows)
    hc_precision = hc_picks_correct / hc_picks_all if hc_picks_all else None
    hc_coverage = focused_with_hc_pick / n_foc if n_foc else None
    hc_correct_coverage = focused_with_correct_hc_pick / n_foc if n_foc else None
    no_focus_rate = no_focus_hc_picks / n_nofoc if n_nofoc else None
    no_focus_ub95 = clopper_pearson_upper(no_focus_hc_picks, n_nofoc, 0.05) if n_nofoc else None

    if n_nofoc == 0:
        no_focus_status = 'unavailable'
    elif no_focus_hc_picks > 0:
        no_focus_status = 'failed'
    elif no_focus_ub95 <= 0.02:
        no_focus_status = 'verified_below_2pct'
    else:
        no_focus_status = 'unverified_zero_error'

    return dict(
        independentLayouts=len(layouts),
        totalRecords=len(records),
        verdictEligible=verdict_eligible,
        independenceCheck=dict(
            uniqueLayouts=len(layouts),
            uniqueCaptureSequences=len(sequences),
            allIndependent=bool(records and len(layouts) == len(records) and len(sequences) == len(records)),
        ),
        focusedScreens=n_foc,
        verifiedNoFocusScreens=n_nofoc,
        hcPicksAll=hc_picks_all,
        hcPicksCorrect=hc_picks_correct,
        focusedWithHCPick=focused_with_hc_pick,
        focusedWithCorrectHCPick=focused_with_correct_hc_pick,
        noFocusFalsePicks=no_focus_hc_picks,
        hcPrecision=round(hc_precision, 4) if hc_precision is not None else None,
        hcPrecisionCI95=clopper_pearson_ci(hc_picks_correct, hc_picks_all) if hc_picks_all else None,
        hcCoverage=round(hc_coverage, 4) if hc_coverage is not None else None,
        hcCoverageCI95=clopper_pearson_ci(focused_with_hc_pick, n_foc) if n_foc else None,
        hcCorrectCoverage=round(hc_correct_coverage, 4) if hc_correct_coverage is not None else None,
        hcCorrectCoverageCI95=clopper_pearson_ci(focused_with_correct_hc_pick, n_foc) if n_foc else None,
        misses90Gate=(hc_coverage is not None and hc_coverage < 0.90),
        noFocusFalseRate=round(no_focus_rate, 4) if no_focus_rate is not None else None,
        noFocusFalseRateCI95=clopper_pearson_ci(no_focus_hc_picks, n_nofoc) if n_nofoc else None,
        noFocusUpperBound95=round(no_focus_ub95, 4) if no_focus_ub95 is not None else None,
        noFocusStatus=no_focus_status,
        noFocusTarget2PctVerified=bool(no_focus_ub95 is not None and no_focus_ub95 <= 0.02),
        stageAttribution=dict(
            preDedupeRecallBySource={k: f'{v[0]}/{v[1]}' for k, v in sorted(pre_dedupe_hits.items())},
            postDedupeRetention=f'{post_dedupe_hits}/{n_foc}',
            conditionalTop1Ranking=f'{ranking_hits}/{post_dedupe_hits}',
        ),
    )


def evaluate_hcf_by_app(records, min_independent_layouts=30, iou_threshold=0.50):
    """Compute overall, per-app (with low-sample flag), and equal-app means for HCF records."""
    overall = evaluate_hcf_records(
        records,
        min_independent_layouts=min_independent_layouts,
        iou_threshold=iou_threshold,
    )
    apps = sorted({r.get('appSlug') or r.get('app') or 'unknown' for r in records})
    per_app = {}
    for app in apps:
        app_rows = [r for r in records if (r.get('appSlug') or r.get('app') or 'unknown') == app]
        m = evaluate_hcf_records(app_rows, min_independent_layouts=1, iou_threshold=iou_threshold)
        m['lowStatisticalWeight'] = len(app_rows) < 5
        per_app[app] = m

    def _equal_mean(key):
        vals = [per_app[a][key] for a in apps if per_app[a][key] is not None]
        return round(sum(vals) / len(vals), 4) if vals else None

    equal_app_means = dict(
        appsIncluded=len(apps),
        hcPrecision=_equal_mean('hcPrecision'),
        hcCoverage=_equal_mean('hcCoverage'),
        hcCorrectCoverage=_equal_mean('hcCorrectCoverage'),
    )
    return dict(
        overall=overall,
        equalAppMeans=equal_app_means,
        perApp=per_app,
    )
