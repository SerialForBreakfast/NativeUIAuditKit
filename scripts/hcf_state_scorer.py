"""Score HCF picks over the 4 focus states of tvbench-hcf-protocol-v1, with TTR gates and clustered bootstrap intervals.

Point estimates, Clopper-Pearson intervals and per-app tables come from `hcf_metrics670`, so this scorer and the
HCF670 scorecard agree on every count. This module adds:
- the `focused_cue_obscured` and `unknown` slices, reported and never merged into the gated denominators;
- the profile gate: a high-confidence pick on a frame without verified HCF evidence is a protocol violation;
- percentile intervals from a bootstrap that resamples whole clusters (default `layoutId`), because frames of one
  layout are not independent;
- gate verdicts from `Research/Contracts/tvbench-hcf-gates-v1.json`.
A gate's bound is the worse of the clustered bootstrap bound and the exact one-sided Clopper-Pearson bound, because
the bootstrap collapses to 0 or 1 when a slice has no errors (protocol section 5: 0 errors in 149 no-focus frames
for a 2% claim). A gate passes only when that bound clears the threshold, the frames cover enough independent
layouts, and every scored frame has a captured, unauthored profile.
Usage: hcf_state_scorer.py FRAMES.json PREDICTIONS.json [--gates GATES.json] [--out scorecard.json]
"""
import argparse
import json
from pathlib import Path

import numpy as np

import hcf_metrics670 as hm
import research_queue as q
from hcf_frames import STATES, decision_evidence, profile_verified, validate_frames

PREDICTIONS = 'hcf-predictions-v1'
SCORECARD = 'hcf-state-scorecard-v1'
GATES = q.ROOT / 'Research/Contracts/tvbench-hcf-gates-v1.json'
HC = 'high_confidence_focused'
BANDS = {HC, 'low_confidence', 'no_pick', 'profile_unverified'}
# Numerator and denominator columns for each gated ratio.
RATIOS = dict(hcPrecision=('correct', 'gatedPick'), hcCoverage=('focusedPick', 'focused'),
              hcCorrectCoverage=('correct', 'focused'), noFocusFalseRate=('noFocusPick', 'noFocus'))
COLUMNS = ('correct', 'gatedPick', 'focusedPick', 'focused', 'noFocusPick', 'noFocus')
OPS = {'>=': lambda value, limit: value >= limit, '<=': lambda value, limit: value <= limit}


def validate_predictions(doc, frames):
    q.require(isinstance(doc, dict) and doc.get('version') == PREDICTIONS, 'predictions_version')
    rows = doc.get('rows')
    q.require(isinstance(rows, list), 'predictions_rows')
    by_id = {}
    for row in rows:
        q.require(isinstance(row, dict) and set(row) <= {'id', 'band', 'box', 'score', 'detail'}, 'prediction_fields')
        q.require(row['id'] not in by_id, 'prediction_duplicate')
        q.require(row.get('band') in BANDS, 'prediction_band')
        q.require(row['band'] != HC or (isinstance(row.get('box'), list) and len(row['box']) == 4), 'prediction_pick_box')
        by_id[row['id']] = row
    q.require(set(by_id) == {f['id'] for f in frames}, 'prediction_membership')
    return by_id


def load_gates(path=GATES):
    return check_gates(q.load(path))


def check_gates(doc):
    q.require(doc.get('version') == 'tvbench-hcf-gates-v1', 'gates_version')
    for gate in doc['gates'] + doc.get('reportOnly', []):
        q.require(gate['metric'] in RATIOS and gate['op'] in OPS and 0 <= gate['threshold'] <= 1, 'gate_definition')
    return doc


def _is_hc(row):
    return row['band'] == HC and row.get('box') is not None


def frame_outcome(frame, row, iou_threshold=0.5):
    """Per-frame counts that every ratio is built from."""
    pick = _is_hc(row)
    state = frame['focusState']
    correct = bool(pick and state == 'focused' and hm.box_iou(
        hm.clip_box_to_image(row['box'], frame['width'], frame['height']), frame['targetBox']) >= iou_threshold)
    return dict(correct=int(correct), gatedPick=int(pick and state in ('focused', 'verified_no_focus')),
                focusedPick=int(pick and state == 'focused'), focused=int(state == 'focused'),
                noFocusPick=int(pick and state == 'verified_no_focus'), noFocus=int(state == 'verified_no_focus'))


def _ratio(n, d):
    return round(n / d, 4) if d else None


def clustered_bootstrap(outcomes, clusters, iterations=2000, alpha=0.05, seed=670):
    """Percentile intervals and one-sided bounds for each ratio, resampling whole clusters with replacement."""
    keys = sorted(set(clusters))
    index = {k: i for i, k in enumerate(keys)}
    sums = np.zeros((len(keys), len(COLUMNS)), dtype=np.int64)
    for outcome, cluster in zip(outcomes, clusters):
        sums[index[cluster]] += [outcome[c] for c in COLUMNS]
    draws = np.random.default_rng(seed).integers(0, len(keys), size=(iterations, len(keys)))
    totals = sums[draws].sum(axis=1)
    result = {}
    for name, (num, den) in RATIOS.items():
        n, d = totals[:, COLUMNS.index(num)], totals[:, COLUMNS.index(den)]
        valid = d > 0
        if not valid.any():
            result[name] = None
            continue
        values = n[valid] / d[valid]
        result[name] = dict(
            interval=[round(float(np.quantile(values, alpha / 2)), 4), round(float(np.quantile(values, 1 - alpha / 2)), 4)],
            lowerBound=round(float(np.quantile(values, alpha)), 4), upperBound=round(float(np.quantile(values, 1 - alpha)), 4),
            resamplesWithDenominator=int(valid.sum()))
    return dict(clusters=len(keys), iterations=iterations, alpha=alpha, seed=seed, metrics=result)


def exact_bound(gate, totals, alpha):
    """One-sided exact binomial bound in the gate's direction, from the same counts as the point estimate."""
    num, den = RATIOS[gate['metric']]
    if not totals[den]:
        return None
    if gate['op'] == '>=':
        return round(hm.clopper_pearson_lower(totals[num], totals[den], alpha), 4)
    return round(hm.clopper_pearson_upper(totals[num], totals[den], alpha), 4)


def gate_verdict(gate, metrics, totals, bootstrap, eligible):
    value, interval = metrics[gate['metric']], bootstrap['metrics'].get(gate['metric'])
    if value is None or interval is None:
        return dict(gate, value=None, verdict='not_measured')
    resampled = interval['lowerBound'] if gate['op'] == '>=' else interval['upperBound']
    exact = exact_bound(gate, totals, bootstrap['alpha'])
    bound = min(resampled, exact) if gate['op'] == '>=' else max(resampled, exact)
    point, bounded = OPS[gate['op']](value, gate['threshold']), OPS[gate['op']](bound, gate['threshold'])
    verdict = 'fail' if not point else ('pass' if bounded and eligible else 'provisional_pass')
    return dict(gate, value=value, bound=bound, bootstrapBound=resampled, exactBound=exact, pointPass=point,
                boundPass=bounded, verdict=verdict)


def _metrics(outcomes):
    totals = {c: sum(o[c] for o in outcomes) for c in COLUMNS}
    return totals, {name: _ratio(totals[n], totals[d]) for name, (n, d) in RATIOS.items()}


def score(frames, predictions, gates):
    """Return the scorecard for one arm's predictions on one frames document."""
    iou = gates['iouThreshold']
    rows = [predictions[f['id']] for f in frames]
    outcomes = [frame_outcome(f, r, iou) for f, r in zip(frames, rows)]
    totals, metrics = _metrics(outcomes)
    records = [dict(layoutId=f['layoutId'], captureSequence=f['layoutId'], appSlug=f['app'], width=f['width'],
                    height=f['height'], focusState=f['focusState'], targetBox=f['targetBox'], band=r['band'],
                    selectedBox=r.get('box') if _is_hc(r) else None) for f, r in zip(frames, rows)]
    reference = hm.evaluate_hcf_by_app(records, min_independent_layouts=gates['minIndependentLayouts'], iou_threshold=iou)
    for name in RATIOS:
        q.require(reference['overall'][name] == metrics[name],
                  'scorer_disagrees_with_hcf_metrics670:' + name)
    boot = gates['bootstrap']
    bootstrap = clustered_bootstrap(outcomes, [f[boot['clusterKey']] for f in frames], boot['iterations'], boot['alpha'], boot['seed'])
    evidence = all(decision_evidence(f) for f in frames)
    eligible = reference['overall']['verdictEligible'] and evidence
    verdicts = [gate_verdict(g, metrics, totals, bootstrap, eligible) for g in gates['gates']]
    slices = {}
    for state in ('focused_cue_obscured', 'unknown'):
        members = [(f, r) for f, r in zip(frames, rows) if f['focusState'] == state]
        slices[state] = dict(frames=len(members), hcPicks=sum(_is_hc(r) for _, r in members),
                             picksOnVisibleCue=sum(_is_hc(r) and f['targetBox'] is not None and hm.box_iou(
                                 hm.clip_box_to_image(r['box'], f['width'], f['height']), f['targetBox']) >= iou for f, r in members))
    unverified = [(f, r) for f, r in zip(frames, rows) if not profile_verified(f)]
    violations = sum(_is_hc(r) for _, r in unverified)
    by_resolution = {}
    for label in sorted({f['resolution'] for f in frames}):
        by_resolution[label] = _metrics([o for o, f in zip(outcomes, frames) if f['resolution'] == label])[0]
    per_seed = {}
    for seed in sorted({f['seed'] for f in frames if f['seed'] is not None}):
        members = [o for o, f in zip(outcomes, frames) if f['seed'] == seed]
        counts, values = _metrics(members)
        per_seed[str(seed)] = dict(frames=len(members), counts=counts, metrics=values)
    gated = [v for v in verdicts if v['verdict'] != 'not_measured']
    overall = ('fail' if violations or any(v['verdict'] == 'fail' for v in verdicts) else
               'pass' if gated and len(gated) == len(verdicts) and all(v['verdict'] == 'pass' for v in verdicts) else
               'provisional')
    return dict(version=SCORECARD, verdict=overall, decisionEligible=eligible, gatesStatus=gates.get('status'),
                profileSources={source: sum(f['profileSource'] == source for f in frames) for source in ('capture', 'declaration', 'authored')},
                authoredFrames=sum(f['authored'] for f in frames),
                independentLayouts=reference['overall']['independentLayouts'], minIndependentLayouts=gates['minIndependentLayouts'],
                stateCounts={s: sum(f['focusState'] == s for f in frames) for s in STATES}, counts=totals, metrics=metrics,
                clopperPearson95={k: reference['overall'][k + 'CI95'] for k in ('hcPrecision', 'hcCoverage', 'hcCorrectCoverage', 'noFocusFalseRate')},
                noFocusStatus=reference['overall']['noFocusStatus'], bootstrap=bootstrap, gates=verdicts,
                reportOnly=[gate_verdict(g, metrics, totals, bootstrap, eligible) for g in gates.get('reportOnly', [])],
                slices=slices, profileGate=dict(unverifiedFrames=len(unverified), hcPicksOnUnverified=violations),
                byResolution=by_resolution, perSeed=per_seed, equalAppMeans=reference['equalAppMeans'],
                perApp={app: {k: m[k] for k in ('focusedScreens', 'verifiedNoFocusScreens', 'hcPicksAll', 'hcPicksCorrect',
                                                 'noFocusFalsePicks', 'lowStatisticalWeight')} for app, m in reference['perApp'].items()})


def score_files(frames_path, predictions_path, gates_path=GATES):
    frames = validate_frames(q.load(frames_path))
    doc = q.load(predictions_path)
    card = score(frames, validate_predictions(doc, frames), load_gates(gates_path))
    card.update(arm=doc.get('arm'), policy=doc.get('policy'))
    return card


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frames', type=Path)
    parser.add_argument('predictions', type=Path)
    parser.add_argument('--gates', type=Path, default=GATES)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    card = score_files(args.frames, args.predictions, args.gates)
    if args.out:
        q.save(args.out, card, replace=True)
    print(json.dumps({k: card[k] for k in ('verdict', 'decisionEligible', 'stateCounts', 'metrics')}, indent=2))


if __name__ == '__main__':
    main()
