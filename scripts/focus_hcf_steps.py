"""Queue steps for the Focus and HCF template arms (`focus_hcf_templates`). No model acceptance or promotion.

Each step reads its frozen `templateConfig` from the job spec, reads dependency outputs through
`dependencies.json`, and writes into OUT. A failure records `template-result.json` before it propagates.
"""
import json
from pathlib import Path
import time

import research_queue as q
from experiment_templates import checked

OUT = None


def context():
    return q.load(OUT.parents[2] / 'spec.json')['templateConfig']


def deps():
    refs = [p for d in q.load(OUT / 'dependencies.json') for p in d['outputs']]
    q.save(OUT / 'sources.json', refs, replace=True)
    return {Path(p['path']).name: checked(p) for p in refs}


def eval_frames(config):
    from hcf_frames import validate_frames
    frames = validate_frames(q.load(checked(config['frames'])))
    for f in frames:
        checked(f['image'])
    selected = [f for f in frames if f['role'] in config['evalRoles']]
    q.require(selected, 'no_evaluation_frames')
    return frames, selected


def _save_rows(name, config, policy, rows):
    import hcf_arm_policies as pol
    pol.write_rows(OUT / name, config['arm'], policy, rows)


def rules_at(config):
    import hcf_arm_policies as pol
    checked(config['model'])
    _, frames = eval_frames(config)
    rows, proposals = pol.rules_rows(frames, margin=config['parameters']['margin'])
    _save_rows('predictions.json', config, 'hcf-rules-670', rows)
    q.save(OUT / 'proposals.json', dict(version='hcf-proposals-v1', proposals=proposals), replace=True)


def rescore_at(config):
    import focus_ring_cpu as frc
    import hcf_arm_policies as pol
    inputs = deps()
    weights = inputs['final.pt'] if 'final.pt' in inputs else checked(config['model'])
    _, frames = eval_frames(config)
    proposals = q.load(inputs['proposals.json'])['proposals'] if 'proposals.json' in inputs else {}
    p = config['parameters']
    rows = pol.rescore_rows(frames, proposals, frc.probability_fn(weights), p['candidateSource'], p['focusThreshold'], p['ambiguityThreshold'])
    _save_rows('predictions.json', config, 'focusring-rescore', rows)


def _detections(config):
    import hcf_arm_policies as pol
    return pol.load_detections(q.load(checked(config['detections'])))


def selector_fit_at(config):
    import torch
    import comparative_focus604 as cf
    import hcf_arm_policies as pol
    frames, _ = eval_frames(config)
    detections, class_names = _detections(config)
    p = config['parameters']
    from focus_hcf_templates import require_training_frames
    train = [f for f in frames if f['role'] == 'train']
    require_training_frames(train, p)
    screens, skipped = pol.selector_screens(train, detections, class_names, p['nested'])
    bundle = cf.fit_comparative_selector(screens, seed=p['seed'], epochs=p['epochs'])
    torch.save(pol.pack_selector(bundle), OUT / 'selector.pt')
    q.save(OUT / 'model.json', dict(version='hcf-selector-receipt-v1', path=str(OUT / 'selector.pt'), sha256=q.digest(OUT / 'selector.pt'),
           trainScreens=len(screens), skipped=skipped, trainStats=bundle['trainStats'],
           developmentOnly=any(f['authored'] for f in train), modelAccepted=False), replace=True)
    q.save(OUT / 'artifact-receipt.json', dict(version='research-artifact-v1', outputs=[
        dict(path=name, sha256=q.digest(OUT / name)) for name in ('selector.pt', 'model.json')]), replace=True)


def selector_predict_at(config):
    import torch
    import hcf_arm_policies as pol
    inputs = deps()
    receipt = q.load(inputs['model.json'])
    q.require(q.digest(inputs['selector.pt']) == receipt['sha256'], 'selector_changed')
    _, frames = eval_frames(config)
    detections, class_names = _detections(config)
    packed = torch.load(inputs['selector.pt'], map_location='cpu', weights_only=True)
    _save_rows('predictions.json', config, 'comparative-selector-refit',
               pol.selector_rows(frames, detections, class_names, packed, config['parameters']['nested']))


def focused_decode_at(config):
    import hcf_arm_policies as pol
    checked(config['detector'])
    _, frames = eval_frames(config)
    detections, _ = _detections(config)
    p = config['parameters']
    _save_rows('predictions.json', config, 'focused-class-own-score',
               pol.focused_class_rows(frames, detections, p['focusedThreshold'], p['focusedLowThreshold']))


def train_at(config):
    import focus_ring_cpu as frc
    p = config['parameters']
    from focus_hcf_templates import require_training_frames
    crops = checked(config['crops'])
    rows = frc.validate_crops(q.load(crops))
    for row in rows:
        checked(dict(path=row['path'], sha256=row['sha256']))
    frames = {f['id']: f for f in eval_frames(config)[0]}
    trained = [frames[r['frame']] for r in rows]
    require_training_frames(trained, p)
    report = frc.train(crops, checked(config['initialization']), OUT, p['epochs'], p['seed'], p['threads'])
    export = frc.export(OUT / 'final.pt', OUT / 'coreml', config['id'],
                        [r for r in frc.validate_crops(q.load(crops)) if r['role'] == 'development'][:16])
    q.save(OUT / 'model.json', dict(version='focus-ring-cpu-receipt-v1', path=str(OUT / 'final.pt'), sha256=report['weightsSHA256'],
           coreml=dict(package='coreml/FocusRingDetector.mlpackage', sizeBytes=export['size_bytes'],
                       predictionChecked=export['coremlPredictionChecked']),
           developmentOnly=any(f['authored'] for f in trained), modelAccepted=False), replace=True)


def score_at(config):
    from hcf_state_scorer import load_gates, score, validate_predictions
    inputs = deps()
    _, frames = eval_frames(config)
    doc = q.load(inputs['predictions.json'])
    card = score(frames, validate_predictions(doc, frames), load_gates(checked(config['gates'])))
    card.update(arm=config['arm'], policy=doc.get('policy'), evalRoles=config['evalRoles'], modelAccepted=False,
                limitation='Development evidence only. No promotion; results stay provisional until Joe approves them.')
    q.save(OUT / 'scorecard.json', card, replace=True)
    lines = [f"# {config['id']} ({config['arm']})", '', f"Verdict: {card['verdict']} (decision eligible: {card['decisionEligible']}, "
             f"{card['independentLayouts']} of {card['minIndependentLayouts']} layouts)", '',
             '| Gate | Value | Bound | Verdict |', '|---|---|---|---|']
    lines += [f"| {g['id']} {g['op']} {g['threshold']} | {g.get('value')} | {g.get('bound')} | {g['verdict']} |" for g in card['gates']]
    lines += ['', 'Gates status: ' + str(card['gatesStatus']), '', 'State counts: ' + json.dumps(card['stateCounts']), '']
    if card['perSeed']:
        lines += ['| Seed | Frames | hcPrecision | hcCorrectCoverage | noFocusFalseRate |', '|---|---|---|---|---|']
        lines += [f"| {seed} | {row['frames']} | {row['metrics']['hcPrecision']} | {row['metrics']['hcCorrectCoverage']} | "
                  f"{row['metrics']['noFocusFalseRate']} |" for seed, row in card['perSeed'].items()]
        lines.append('')
    (OUT / 'scorecard.md').write_text('\n'.join(lines))


STEPS = dict(rules=rules_at, rescore=rescore_at, selector_fit=selector_fit_at, selector_predict=selector_predict_at,
             focused_decode=focused_decode_at, train=train_at, score=score_at)


def guarded(step):
    start = time.monotonic()
    try:
        STEPS[step](context())
        q.save(OUT / 'template-result.json', dict(step=step, execution='complete', modelAccepted=False,
               seconds=time.monotonic() - start), replace=True)
    except Exception as error:
        q.save(OUT / 'template-result.json', dict(step=step, execution='failed', code=str(error)[:500],
               errorType=type(error).__name__, modelAccepted=False, seconds=time.monotonic() - start,
               nextAction='Repair this requirement before an explicit replacement attempt.'), replace=True)
        raise


def rules(): guarded('rules')
def rescore(): guarded('rescore')
def selector_fit(): guarded('selector_fit')
def selector_predict(): guarded('selector_predict')
def focused_decode(): guarded('focused_decode')
def train(): guarded('train')
def score(): guarded('score')
