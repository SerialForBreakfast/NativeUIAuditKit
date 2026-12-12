"""Focus and HCF experiment templates for the research queue. Registration never approves or starts work.

Five arms, each a pinned research-spec-v2 chain that ends in an `hcf-state-scorecard-v1` (tvbench-hcf-protocol-v1):
  hcf-rules        rules only: HCF ring and filled-row proposer, unique or margin winner.
  hcf-rules-model  rules plus model: FocusRing rescoring of the rule proposals (or annotated controls).
  h3-arm-s         H3 arm S: comparative selector refit on detector boxes, nested filter optional.
  h3-arm-f         H3 arm F: decode of a detector `focused` class from its own score. Detector training stays T107.
  hardneg          HARDNEG596: CPU FocusRing retrain on hard-negative crops, or the `plain` control with background
                   negatives only, then rescoring.
Inputs are `hcf-frames-v1` (from `hcf_frames.py` over annotation schema v1.3 sidecars) and pinned arm inputs.
Templates score calibration and development frames only. Sealed-test frames are scored once, after thresholds are
frozen (protocol section 6.6), by a separate step that these templates never register.
Training steps (hardneg retrain, h3-arm-s selector refit) refuse authored frames unless the description sets
`allowAuthoredTraining`, which marks the resulting model as development only.
"""
import argparse
import json
from pathlib import Path

import research_queue as q
import experiment_templates
from experiment_templates import checked, pin

VERSION = 'focus-hcf-description-v1'
TASK = 'FOCUSHCF'
OWNER_DEFAULT = 'Maximum-mini-NUIAK'
SOURCES = ('focus_hcf_steps.py', 'focus_hcf_templates.py', 'hcf_frames.py', 'hcf_state_scorer.py', 'hcf_arm_policies.py',
           'hcf_metrics670.py', 'experiment_templates.py')
ARM_SOURCES = {
    'hcf-rules': ('hcf_outer_ring670.py', 'eval_hcf_baselines670.py'),
    'hcf-rules-model': ('hcf_outer_ring670.py', 'eval_hcf_baselines670.py', 'focus_ring_cpu.py', 'focus_ring_backbone.py',
                        'prepare_focus556_corpus.py'),
    'h3-arm-s': ('comparative_focus604.py', 'nested_filter666.py', 'tvbench.py'),
    'h3-arm-f': ('tvbench.py',),
    'hardneg': ('hcf_outer_ring670.py', 'eval_hcf_baselines670.py', 'focus_ring_cpu.py', 'focus_ring_backbone.py',
                'prepare_focus556_corpus.py', 'export_focus_ring_coreml.py', 'train_focus_ring_detector.py'),
}
RESCORE_DEFAULTS = dict(margin=0.15, candidateSource='proposals', focusThreshold=0.85, ambiguityThreshold=0.70)
ARMS = {
    'hcf-rules': dict(inputs=(), parameters=dict(margin=0.15),
                      comparison='Same frames, roles and gates for every arm. Only the pick policy changes.'),
    'hcf-rules-model': dict(inputs=('model',), parameters=RESCORE_DEFAULTS,
                            comparison='Same rule proposals as hcf-rules. Only the FocusRing rescoring is added.'),
    'h3-arm-s': dict(inputs=('detections',), parameters=dict(nested=True, seed=604, epochs=35, allowAuthoredTraining=False),
                     comparison='Same detector boxes as h3-arm-f. Only the selector, refit on train frames, picks.'),
    'h3-arm-f': dict(inputs=('detections',), parameters=dict(focusedThreshold=0.5, focusedLowThreshold=0.25),
                     comparison='Same detector run as h3-arm-s. Only the focused class score picks.'),
    'hardneg': dict(inputs=('crops', 'initialization', 'experimentLogRunId'),
                    parameters=dict(RESCORE_DEFAULTS, negatives='hard', epochs=30, seed=371, threads=4, allowAuthoredTraining=False),
                    comparison='Same initialization, recipe, seed and positives. Only the negatives change: '
                               'hard (unfocused controls plus background) or plain (background only).'),
}
COMMON = {'version', 'id', 'owner', 'arm', 'question', 'decision', 'frames', 'evalRoles', 'parameters'}
EVAL_ROLES = {'calibration', 'development'}
TRAINING_SECONDS = 43_200
TRAINING_BYTES = 1_000_000_000
NEXT = dict(supported='Record the scorecard as development evidence and decide the next arm with Joe.',
            contradicted='Keep the failed gate and its frames; repair the arm or retire it in the plan.')


def catalog():
    return [dict(arm=arm, requiredInputs=sorted(COMMON | set(row['inputs'])), parameters=row['parameters'],
                 controlledComparison=row['comparison'], owner=OWNER_DEFAULT, modelAccepted=False) for arm, row in ARMS.items()]


def parameters_for(doc):
    defaults = ARMS[doc['arm']]['parameters']
    given = doc['parameters']
    q.require(isinstance(given, dict) and set(given) <= set(defaults), 'parameters_fields')
    merged = dict(defaults, **given)
    for key, default in defaults.items():
        q.require(type(merged[key]) is type(default) or (type(default) is float and type(merged[key]) is int), 'parameter_type:' + key)
    if 'candidateSource' in merged:
        q.require(merged['candidateSource'] in ('proposals', 'controls'), 'parameter_candidate_source')
    if 'negatives' in merged:
        q.require(merged['negatives'] in ('hard', 'plain'), 'parameter_negatives')
    if 'epochs' in merged and doc['arm'] == 'hardneg':
        q.require(1 <= merged['epochs'] <= 30, 'parameter_epochs')
    return merged


def require_training_frames(frames, parameters):
    q.require(parameters['allowAuthoredTraining'] or not any(f['authored'] for f in frames), 'authored_frames_in_training')


def validate(doc):
    """Return (frames, evaluation frames, parameters). Every pinned input must match its digest."""
    from hcf_frames import validate_frames
    from research_trust import OWNER
    q.require(isinstance(doc, dict) and doc.get('arm') in ARMS, 'arm_unknown')
    q.require(set(doc) == COMMON | set(ARMS[doc['arm']]['inputs']), 'description_fields')
    q.require(doc['version'] == VERSION, 'description_version')
    q.require(isinstance(doc['id'], str) and q.ID.fullmatch(doc['id']) and len(doc['id']) <= 40, 'description_id')
    q.require(isinstance(doc['owner'], str) and OWNER.fullmatch(doc['owner']), 'description_owner')
    for key in ('question', 'decision'):
        q.require(isinstance(doc[key], str) and 12 <= len(doc[key]) <= 2000, 'description_' + key)
    q.require(isinstance(doc['evalRoles'], list) and doc['evalRoles'] and set(doc['evalRoles']) <= EVAL_ROLES, 'eval_roles')
    frames = validate_frames(q.load(checked(doc['frames'])))
    for f in frames:
        checked(f['image'])
    selected = [f for f in frames if f['role'] in doc['evalRoles']]
    q.require(selected, 'no_evaluation_frames')
    parameters = parameters_for(doc)
    if doc['arm'] == 'hcf-rules-model':
        checked(doc['model'])
    if doc['arm'] in ('h3-arm-s', 'h3-arm-f'):
        from hcf_arm_policies import load_detections
        detections = q.load(checked(doc['detections']))
        load_detections(detections)
        checked(detections['detector'])
        if doc['arm'] == 'h3-arm-s':
            train = [f for f in frames if f['role'] == 'train']
            q.require(train, 'selector_needs_train_frames')
            require_training_frames(train, parameters)
    if doc['arm'] == 'hardneg':
        from focus_ring_cpu import TRAINABLE_ROLES, validate_crops
        crops = q.load(checked(doc['crops']))
        for row in validate_crops(crops):
            checked(dict(path=row['path'], sha256=row['sha256']))
        q.require(crops['negatives'] == parameters['negatives'], 'crops_negatives_mismatch')
        by_id = {f['id']: f for f in frames}
        q.require({r['frame'] for r in crops['rows']} <= set(by_id), 'crops_frames_mismatch')
        for row in crops['rows']:
            q.require(row['role'] == TRAINABLE_ROLES.get(by_id[row['frame']]['role']), 'crops_role_mismatch:' + row['id'])
        require_training_frames([by_id[r['frame']] for r in crops['rows']], parameters)
        checked(doc['initialization'])
        q.require(isinstance(doc['experimentLogRunId'], str) and q.ID.fullmatch(doc['experimentLogRunId']), 'experiment_log_id')
    return frames, selected, parameters


def _job(doc, step, kind, inputs, evidence, dependencies=(), config=None, training=None):
    authority = 'training' if training else 'diagnostic'
    spec = dict(version='research-spec-v2', id=f"{doc['id']}-{step.replace('_', '-')}", task=TASK, owner=doc['owner'],
                kind='screen', authority=authority, jobKind=kind, question=doc['question'], hypothesis=doc['question'],
                controlledComparison=ARMS[doc['arm']]['comparison'], decisionRule=doc['decision'], nextActionByOutcome=NEXT,
                inputs=list({p['path']: p for p in inputs}.values()), dependencies=list(dependencies), stage=[],
                evidence=evidence, adapter=dict(type='python-callable', steps=['focus_hcf_steps.' + step],
                                                outputAttributes=['focus_hcf_steps.OUT']),
                limits=dict(timeoutSeconds=TRAINING_SECONDS if training else q.DIAGNOSTIC_SECONDS,
                            maxOutputBytes=TRAINING_BYTES if training else q.DIAGNOSTIC_BYTES, maxAttempts=1),
                templateConfig=dict(config or {}, id=f"{doc['id']}-{step.replace('_', '-')}"))
    if training:
        spec['training'] = training
    q.validate(spec)
    return spec


def _dep(spec, outputs):
    return dict(job=spec['id'], specSHA256=q.text_digest(spec), outputs=list(outputs))


def build(doc):
    """Return the arm's fully pinned job chain without writing files."""
    frames, selected, parameters = validate(doc)
    arm = doc['arm']
    source = [pin(q.MODULES / name) for name in SOURCES + ARM_SOURCES[arm]]
    images = [f['image'] for f in frames]
    base = source + [doc['frames']] + images
    config = dict(arm=arm, frames=doc['frames'], evalRoles=doc['evalRoles'], parameters=parameters)
    count = len(selected)
    reads = [doc['frames']['path']]
    specs = []

    def evaluation(step, extra_inputs, model_path, dependencies=(), extra_config=None):
        model_reads = [model_path] if model_path else []
        return _job(doc, step, 'evaluation', base + extra_inputs,
                    dict(reads=reads + model_reads, **({'model': model_path} if model_path else {}),
                         predictions='predictions.json', membershipCount=count),
                    dependencies, dict(config, **(extra_config or {})))

    if arm in ('hcf-rules', 'hcf-rules-model', 'hardneg'):
        rule_source = pin(q.MODULES / 'hcf_outer_ring670.py')
        specs.append(evaluation('rules', [], rule_source['path'], extra_config=dict(model=rule_source)))
    if arm == 'hcf-rules-model':
        specs.append(evaluation('rescore', [doc['model']], doc['model']['path'], [_dep(specs[0], ['proposals.json'])],
                                dict(model=doc['model'])))
    if arm == 'hardneg':
        crops = q.load(checked(doc['crops']))
        crop_pins = [dict(path=r['path'], sha256=r['sha256']) for r in crops['rows']]
        training = dict(experimentLogRunId=doc['experimentLogRunId'], membership=[doc['crops']],
                        initialization=doc['initialization'], epochs=parameters['epochs'],
                        storageBudgetBytes=2 * TRAINING_BYTES, resume='restart',
                        acceptanceEvidence='Fixed-last CPU weights, history and report; Core ML package exported but '
                                           'prediction parity pending on macOS. Development scorecard only, no promotion.')
        train = _job(doc, 'train', 'training', source + crop_pins,
                     dict(reads=[doc['crops']['path'], doc['initialization']['path']], weights='final.pt',
                          history='history.json', trainingReport='training-report.json'),
                     config=dict(config, crops=doc['crops'], initialization=doc['initialization']), training=training)
        specs.append(train)
        specs.append(evaluation('rescore', [], None, [_dep(specs[0], ['proposals.json']), _dep(train, ['model.json', 'final.pt'])]))
    if arm == 'h3-arm-s':
        detections = q.load(checked(doc['detections']))
        fit = _job(doc, 'selector_fit', 'artifact', base + [doc['detections'], detections['detector']],
                   dict(reads=reads + [doc['detections']['path']], artifactReceipt='artifact-receipt.json'),
                   config=dict(config, detections=doc['detections']))
        specs.append(fit)
        specs.append(evaluation('selector_predict', [doc['detections']], None, [_dep(fit, ['model.json', 'selector.pt'])],
                                dict(detections=doc['detections'])))
    if arm == 'h3-arm-f':
        detector = q.load(checked(doc['detections']))['detector']
        specs.append(evaluation('focused_decode', [doc['detections'], detector], detector['path'],
                                extra_config=dict(detections=doc['detections'], detector=detector)))
    gates = pin(q.ROOT / 'Research/Contracts/tvbench-hcf-gates-v1.json')
    specs.append(_job(doc, 'score', 'aggregation', base + [gates], dict(reads=reads + [gates['path']], citations='sources.json'),
                      [_dep(specs[-1], ['predictions.json'])], dict(config, gates=gates)))
    return specs


def register(doc, queue=q.QUEUE):
    """Submit the chain under queue/template-registrations/<id>. Repeat registration is idempotent."""
    return experiment_templates.register(doc, queue, build)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=['catalog', 'preview', 'register'])
    parser.add_argument('description', nargs='?', type=Path)
    parser.add_argument('--queue', type=Path, default=q.QUEUE)
    args = parser.parse_args()
    if args.action == 'catalog':
        value = catalog()
    else:
        q.require(args.description is not None, 'description_required')
        doc = q.load(args.description)
        value = build(doc) if args.action == 'preview' else register(doc, args.queue)
    print(json.dumps(value, indent=2))


if __name__ == '__main__':
    main()
