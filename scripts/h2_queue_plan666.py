"""TRAIN666 H2: compile, approve-limit and submit the H2 detector fits (T107) on membership D2.

Arms (Research/Plans/H2Recipe666.md), 2 seeds each, best epoch on the calibration split:
- A: D1 recipe unchanged (YOLO11n, 640, 100 epochs, augmentation `none`).
- B: A + augmentation `mosaic` (mosaic and shuffled square batches; HSV, scale and translate stay at the Ultralytics defaults).
- C: B + YOLO11s (Joe: "Approve the yolo11s download"). 1 fit needs about 36 h, above the 86,400 s job maximum, so each
  seed runs as 3 chained chunk jobs (epochs 1-34, 35-67, 68-100) of 1 100-epoch schedule. Each chunk resumes the full
  Ultralytics checkpoint of the previous chunk (train_detector604 `stopEpoch`, `startEpoch`, resume inputs).
D2 fits take about 11-13 h (D1: 8.1 h for 5,645 rows). Joe's decision 3 (2026-11-25, "Approve all 3") covers larger limits per
spec hash for H2 fits: each spec gets 86,400 s and 8 GiB counted output, recorded before submission as for H3 arm F.
Successors: `--successor JOB` revokes the approval of 1 unstarted H2 job and submits the same fit as `JOB-r2` with the
current trainer source (the 2026-11-25 trainer fix: the trainer timer uses the recorded job limit, not 43,200 s).
Usage: h2_queue_plan666.py --membership PATH [--arms A B C] [--seeds 371 372] [--successor] [--submit]
"""
import argparse
import json
from pathlib import Path

import hcf_templates395 as ht
import research_approval
import research_execution_policy as policy
import research_extensions as ext
import research_queue as q
from template_inputs398 import pin

OUT = q.ROOT / 'reports/work/TRAIN666/queue-configs'
SECONDS, LIMIT = 86400, 8 << 30
APPROVAL = ('Joe in chat 2026-11-25: "Approve all 3" (H2 decision 3: larger limits per spec hash for H2 fits above 12 h) '
            'and "Yes, train on posters" (poster-grid family in D2). Record: reports/work/user-approvals/train666-h2-*-20261125.json.')
EXPECTED = ('Expected scoreboard change (H2 plan, written before admission): on the 31 layouts, for both seeds of the best arm, '
            'equal-app localization recall at least 0.69 (D1 s372: 0.610); media poster cells at least 50 of 68 and artwork pictures at least 25 of 51; '
            'Plozz recall at least 85 of 137; equal-app precision at least D1 - 0.05; with S0n, focus at least 46 of 58 correct and at most 8 wrong picks. '
            'Arm A is expected to give most of the gain; arms B and C at most 3 points each.')
APPROVAL_P = ('Joe in chat 2026-11-26: "Ok i go with your recommendation" (replace queued H2 arm C with the D2p picture-label '
              'correction; 2 fits with the arm A recipe under the H2 limits of decision 3). Record: reports/work/user-approvals/train666-h2-d2p-20261126.json.')
EXPECTED_P = ('Expected scoreboard change (written before admission, reports/work/TRAIN666/data-gold-standard/README.md): on the 31 layouts, '
              'against arm A of the same seed: media artwork pictures from 1 of 51 to at least 25 of 51 at both seeds; equal-app '
              'localization recall at least +2 points; no app more than 3 points below arm A; equal-app precision at least arm A - 0.05.')
OUTCOMES_P = dict(
    supported='Both seeds reach at least 25 of 51 media pictures and at least +2 recall points over arm A of the same seed.',
    contradicted='Both seeds stay below 10 of 51 media pictures: the missing artwork labels were not the cause of the picture misses.',
    inconclusive='Pictures improve on 1 seed only, or reach 10-24 of 51: report the seed difference and the lost cases before the next fit.')
ARMS = {
    'P': dict(weights='yolo11n.pt', augmentation='none', data='d2p', expected=EXPECTED_P, outcomes=OUTCOMES_P, approval=APPROVAL_P,
              text='Arm A recipe on D2p: D2 rows unchanged, plus picture boxes from Fixture artwork_geometry (label correction).'),
    'A': dict(weights='yolo11n.pt', augmentation='none', text='D1 recipe unchanged on D2 (poster-grid and training-app real frames added).'),
    'B': dict(weights='yolo11n.pt', augmentation='mosaic', text='Arm A plus mosaic and shuffled square batches.'),
    'C': dict(weights='yolo11s.pt', augmentation='mosaic', text='Arm B with YOLO11s.', chunks=((1, 34), (35, 67), (68, 100))),
}
RESUME = dict(resume='resume.pt', resumeBest='chunk-best.pt', resumeHistory='chunk-results.csv')


def build(membership, arms=('A', 'B'), seeds=(371, 372), out_dir=OUT, suffix=''):
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    mem_pin = pin(q.ROOT / membership); specs = []
    for arm in arms:
        a = ARMS[arm]; weights = q.ROOT / a['weights']
        q.require(weights.is_file(), f'h2_weights_missing:{a["weights"]}')
        init_pin = pin(weights)
        for seed in seeds:
            previous = None
            for index, (start, stop) in enumerate(a.get('chunks', ((1, 100),)), 1):
                chunked = 'chunks' in a
                tag = f'-k{index}' if chunked else ''
                config = dict(initialization=init_pin, epochs=100, imgsz=640, seed=seed, lr0=0.01, batch=8, patience=0,
                              exportCoreML=True, augmentation=a['augmentation'], selection='best')
                if start > 1:
                    config['startEpoch'] = start
                if stop < 100:
                    config['stopEpoch'] = stop
                cfg_path = out_dir / f'cfg-h2-{arm.lower()}-s{seed}{tag}.json'
                q.save(cfg_path, config, replace=True)
                data = a.get('data', 'd2'); expected = a.get('expected', EXPECTED)
                job_id = f'train666-h2{arm.lower()}-{data}-e100-s{seed}{tag}{suffix}'
                inputs = dict(configuration=pin(cfg_path), initialization=init_pin, membership=mem_pin)
                dependencies = []
                if previous is not None:
                    inputs.update({key: dict(job=previous['id'], output=name) for key, name in RESUME.items()})
                    dependencies = [dict(job=previous['id'], specSHA256=q.text_digest(previous), outputs=list(RESUME.values()))]
                chunk_text = (f' Chunk {index} of 3: epochs {start}-{stop} of 1 100-epoch schedule; '
                              + ('the next chunk resumes this checkpoint.' if stop < 100 else 'this chunk gives the fit result.')) if chunked else ''
                spec = ht.build(dict(
                    version='hcf-template-description-v1', id=job_id, task='TRAIN666', owner='Maximum-mini-NUIAK', template='T107',
                    question=(f'H2 arm {arm} (seed {seed}): do Fixture artwork labels (D2p) make the detector find real-app artwork pictures?'
                              if data == 'd2p' else f'H2 arm {arm} (seed {seed}): does D2 data and this recipe find more real-app controls than D1?'),
                    hypothesis=f'H2 arm {arm}: {a["text"]} ' + expected + chunk_text,
                    controlledComparison=f'Pretrained {a["weights"]}, imgsz 640, lr0 0.01, batch 8, 100 epochs, best epoch on calibration, augmentation {a["augmentation"]}, '
                                         'seeds 371 and 372, identical tvbench Core ML scorer, compared with the same '
                                         + ('arm A seed (same rows and recipe; only the picture labels differ).' if data == 'd2p' else 'D1 seed.'),
                    decision=('Partial chunk: do not score. The next chunk resumes its checkpoint. ' if stop < 100 else '') +
                             'Score both seeds with scripts/tvbench.py eval --roles on manifest-31layouts.json plus S0n focus. '
                             'Report the predicted change beside the measured change, lost cases and unsupported classes. Do not promote.',
                    outcomes=a.get('outcomes') or dict(
                        supported='The predictions hold for both seeds of 1 arm, and the gain over D1 exceeds the seed difference.',
                        contradicted='Arm A gains less than 2 recall points over D1 at both seeds: data is not the cause. Report before arms B and C.',
                    ),
                    inputs=inputs, parameters={}, dependencies=dependencies,
                    training=dict(expectedScoreboardChange=expected, experimentLogRunId=f'TRAIN666-H2{arm}-S{seed}{tag.upper()}', initialization=init_pin,
                                  membership=[mem_pin], epochs=100, storageBudgetBytes=LIMIT,
                                  acceptanceEvidence='Paired 31-layout Core ML comparison across seeds 371 and 372 against the same D1 seed.', resume='restart'),
                ))
                q.require(spec['limits']['timeoutSeconds'] == policy.TRAINING_SECONDS, 'policy_timeout_mismatch')
                spec['limits'].update(timeoutSeconds=SECONDS, maxOutputBytes=LIMIT)
                q.validate(spec)
                q.save(out_dir / f'spec-{job_id}.json', spec, replace=True)
                specs.append(spec); previous = spec
    return specs


def submit(specs, queue=q.QUEUE, replaces=None):
    outcomes = []
    for spec in specs:
        q.require(not (queue / 'jobs' / spec['id']).exists(), 'h2_job_exists:' + spec['id'])
    if replaces:
        for old in replaces:
            job = queue / 'jobs' / old
            q.require(q.state(job)[0] == 'pending' and not q.attempts_of(job), 'h2_successor_parent_started:' + old)
        for old in replaces:
            if old in research_approval.approved_map(queue):
                research_approval.revoke(queue, old, 'maintainer', SUCCESSOR)
    for spec in specs:
        approval = APPROVAL_P if '-d2p-' in spec['id'] else APPROVAL
        override = ext.record_limits(queue, spec, 'maintainer', approval)
        q.submit(OUT / f"spec-{spec['id']}.json", queue)
        record = research_approval.approve(queue, spec['id'], 'maintainer', approval)
        outcomes.append(dict(job=spec['id'], specSHA256=q.text_digest(spec), override=override, approvedSHA256=record['sha256']))
    return outcomes


SUCCESSOR = ('Replaced by the -r2 successor before start. The submitted spec pins the earlier train_detector604.py, whose own timer '
             'stopped every fit at 43,200 s although the recorded H2 limit is 86,400 s (decision 3). Same data, configuration, seed and limits.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--membership', required=True); parser.add_argument('--arms', nargs='+', default=['A', 'B'])
    parser.add_argument('--seeds', nargs='+', type=int, default=[371, 372])
    parser.add_argument('--successor', action='store_true', help='Build JOB-r2 successors and revoke the approvals of the unstarted parents')
    parser.add_argument('--submit', action='store_true')
    args = parser.parse_args()
    specs = build(args.membership, tuple(args.arms), tuple(args.seeds), suffix='-r2' if args.successor else '')
    parents = [s['id'][:-3] for s in specs] if args.successor else None
    print(json.dumps(submit(specs, replaces=parents) if args.submit else
                     [dict(id=s['id'], limits=s['limits'], sha256=q.text_digest(s), dependencies=[d['job'] for d in s['dependencies']]) for s in specs], indent=2))
