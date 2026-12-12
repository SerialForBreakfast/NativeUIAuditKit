"""Pick policies for the 5 Focus and HCF template arms. Each returns `hcf-predictions-v1` rows, one per frame.

Every policy runs only on frames with verified HCF profile evidence (tvbench-hcf-protocol-v1 section 4) and emits
`profile_unverified` otherwise. Thresholds default to the values the HCF670 baselines and tvbench already use.
- rules: deterministic HCF ring and filled-row proposer (`hcf_outer_ring670`), unique or margin-separated winner.
- rescore: FocusRing probabilities over candidate crops (proposals or annotated controls).
- selector: H3 arm S, the comparative selector (`comparative_focus604`) refit on detector boxes.
- focused class: H3 arm F, a detector `focused` class read from its own score.
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image

import comparative_focus604 as cf
import hcf_outer_ring670 as hr
import nested_filter666 as nf
import research_queue as q
import tvbench
from eval_hcf_baselines670 import FOCUSRING_AMBIGUITY, FOCUSRING_THRESHOLD, UNIQUE_SCORE_MARGIN, _proposer_candidates_ranked
from hcf_frames import profile_verified
from hcf_metrics670 import box_iou
from hcf_state_scorer import HC, PREDICTIONS

DETECTIONS = 'hcf-detections-v1'
SELECTOR = 'hcf-selector-bundle-v1'


def _row(frame, band, box=None, score=None, detail=None):
    row = dict(id=frame['id'], band=band, box=[round(float(v), 2) for v in box] if box is not None else None,
               score=None if score is None else round(float(score), 6))
    if detail:
        row['detail'] = detail
    return row


def document(arm, policy, rows):
    return dict(version=PREDICTIONS, arm=arm, policy=policy, rows=rows)


def image_path(frame):
    return q.local_path(q.ROOT, frame['image']['path'])


def rules_rows(frames, margin=UNIQUE_SCORE_MARGIN, analyze=hr.analyze_image):
    """Return (rows, proposals by frame id). Proposals feed the rescoring arms unchanged."""
    rows, proposals = [], {}
    for f in frames:
        if not profile_verified(f):
            rows.append(_row(f, 'profile_unverified'))
            proposals[f['id']] = []
            continue
        ranked = _proposer_candidates_ranked(analyze(image_path(f), f['focusStyle'], f['profileEvidenceSHA256']))
        proposals[f['id']] = [dict(box=c['box'], kind=c.get('proposal_kind'), score=c['rankScore']) for c in ranked]
        if not ranked:
            rows.append(_row(f, 'no_pick'))
            continue
        top = ranked[0]
        unique = len(ranked) == 1 or top['rankScore'] - ranked[1]['rankScore'] >= margin
        rows.append(_row(f, HC if unique else 'low_confidence', top['box'], top['rankScore'], dict(candidates=len(ranked))))
    return rows, proposals


def decide_by_probability(probabilities, t_high=FOCUSRING_THRESHOLD, ambiguity=FOCUSRING_AMBIGUITY):
    """FocusRing band: one candidate at or above t_high and every other below the ambiguity threshold."""
    if not probabilities:
        return 'no_pick', None
    order = sorted(range(len(probabilities)), key=lambda i: -probabilities[i])
    top = probabilities[order[0]]
    runner = probabilities[order[1]] if len(order) > 1 else 0.0
    if top >= t_high and runner < ambiguity:
        return HC, order[0]
    return ('low_confidence', order[0]) if top >= ambiguity else ('no_pick', None)


def candidate_boxes(frame, proposals, source):
    if source == 'proposals':
        return [p['box'] for p in proposals.get(frame['id'], [])]
    q.require(source == 'controls', 'candidate_source')
    return [c['box'] for c in frame['controls']]


def rescore_rows(frames, proposals, probability_fn, source='proposals', t_high=FOCUSRING_THRESHOLD, ambiguity=FOCUSRING_AMBIGUITY):
    """`probability_fn(image_path, boxes) -> list[float]` scores every candidate crop of one frame."""
    rows = []
    for f in frames:
        if not profile_verified(f):
            rows.append(_row(f, 'profile_unverified'))
            continue
        boxes = candidate_boxes(f, proposals, source)
        probabilities = [float(p) for p in probability_fn(image_path(f), boxes)] if boxes else []
        q.require(all(math.isfinite(p) and 0 <= p <= 1 for p in probabilities), 'invalid_probability')
        band, index = decide_by_probability(probabilities, t_high, ambiguity)
        rows.append(_row(f, band, boxes[index] if index is not None else None,
                         probabilities[index] if index is not None else None, dict(candidates=len(boxes))))
    return rows


def load_detections(doc):
    q.require(doc.get('version') == DETECTIONS, 'detections_version')
    q.check_pin(doc['detector'])
    rows = {r['id']: r['detections'] for r in doc['rows']}
    q.require(len(rows) == len(doc['rows']), 'detections_duplicate')
    for dets in rows.values():
        for d in dets:
            q.require(set(d) == {'cls', 'box', 'score'} and len(d['box']) == 4, 'detection_fields')
    return rows, doc.get('classNames')


def _focusable(detections, class_names, nested):
    keep = [d for d in detections if tvbench._is_focusable_class(d['cls'], class_names=class_names)]
    if nested:
        keep, _ = nf.drop_nested(keep, lambda d: True)
    return keep


def selector_screens(frames, detections, class_names, nested=True):
    """Screens for `cf.fit_comparative_selector`, matched to detector boxes as in the H3 arm S plan."""
    screens, skipped = [], dict(unmatched=0, noCandidates=0, excludedState=0)
    for f in frames:
        if f['focusState'] not in ('focused', 'verified_no_focus') or not profile_verified(f):
            skipped['excludedState'] += 1
            continue
        boxes = [d['box'] for d in _focusable(detections.get(f['id'], []), class_names, nested)]
        if not boxes:
            skipped['noCandidates'] += 1
            continue
        gt = -1
        if f['focusState'] == 'focused':
            ious = [box_iou(b, f['targetBox']) for b in boxes]
            gt = int(np.argmax(ious))
            if ious[gt] < tvbench.MATCH_IOU:
                skipped['unmatched'] += 1
                continue
        with Image.open(image_path(f)) as im:
            rgb = np.asarray(im.convert('RGB'))
        screens.append(dict(id=f['id'], role=f['role'], sourceRole=f['layoutFamily'],
                            focusState='focused' if f['focusState'] == 'focused' else 'no_focus', gtIndex=gt,
                            features=cf.build_comparative_features(cf.extract_candidate_raw_features(rgb, boxes))))
    return screens, skipped


def pack_selector(bundle):
    import torch
    gate = bundle['gateWeights']
    return dict(version=SELECTOR, mu=torch.from_numpy(bundle['mu']), sd=torch.from_numpy(bundle['sd']),
                scorerState=bundle['scorerState'], inDim=bundle['inDim'], gateThreshold=float(bundle['gateThreshold']),
                gateMu=None if bundle['gateMu'] is None else torch.from_numpy(bundle['gateMu']),
                gateSd=None if bundle['gateSd'] is None else torch.from_numpy(bundle['gateSd']),
                gateWeight=None if gate is None else torch.from_numpy(gate[0]), gateBias=None if gate is None else torch.from_numpy(gate[1]))


def selector_rows(frames, detections, class_names, packed, nested=True, use_gate=True):
    """Apply a packed selector with the same arithmetic as `cf.predict_comparative_on_detections` (PyTorch path)."""
    import torch
    from torch import nn
    q.require(packed.get('version') == SELECTOR, 'selector_version')
    scorer = nn.Sequential(nn.Linear(packed['inDim'], 32), nn.GELU(), nn.Linear(32, 1))
    scorer.load_state_dict(packed['scorerState'])
    scorer.eval()
    mu, sd = packed['mu'].numpy(), packed['sd'].numpy()
    rows = []
    for f in frames:
        if not profile_verified(f):
            rows.append(_row(f, 'profile_unverified'))
            continue
        boxes = [d['box'] for d in _focusable(detections.get(f['id'], []), class_names, nested)]
        if len(boxes) < 2:
            # The comparative gate needs a runner-up; one candidate is never a gated pick (cf.predict behavior).
            rows.append(_row(f, 'no_pick' if use_gate or not boxes else HC, boxes[0] if boxes and not use_gate else None))
            continue
        with Image.open(image_path(f)) as im:
            comp = cf.build_comparative_features(cf.extract_candidate_raw_features(np.asarray(im.convert('RGB')), boxes))
        with torch.no_grad():
            logits = scorer(torch.from_numpy(((comp - mu) / sd).astype(np.float32))).squeeze(-1).numpy()
        probs = np.exp(logits - logits.max())
        probs = probs / probs.sum()
        winner = int(np.argmax(logits))
        gate_prob = 1.0
        if use_gate and packed['gateWeight'] is not None:
            gv = cf._gate_vector(logits, probs, comp, winner)
            gn = (gv - packed['gateMu'].numpy()[0]) / packed['gateSd'].numpy()[0]
            logit = float(np.dot(gn, packed['gateWeight'].numpy()[0]) + packed['gateBias'].numpy()[0])
            gate_prob = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, logit))))
        has_focus = gate_prob >= packed['gateThreshold'] if use_gate else True
        rows.append(_row(f, HC if has_focus else 'no_pick', boxes[winner] if has_focus else None, float(probs[winner]),
                         dict(candidates=len(boxes), gateProbability=round(gate_prob, 6))))
    return rows


def focused_class_rows(frames, detections, t_high=0.5, t_low=0.25, duplicate_iou=0.5):
    """H3 arm F: the `focused` detection is read from its own score, never from a control box's arg-max class."""
    rows = []
    for f in frames:
        if not profile_verified(f):
            rows.append(_row(f, 'profile_unverified'))
            continue
        focused = sorted((d for d in detections.get(f['id'], []) if d['cls'] == 'focused'), key=lambda d: -d['score'])
        if not focused or focused[0]['score'] < t_low:
            rows.append(_row(f, 'no_pick'))
            continue
        top = focused[0]
        rivals = [d for d in focused[1:] if d['score'] >= t_high and box_iou(d['box'], top['box']) < duplicate_iou]
        band = HC if top['score'] >= t_high and not rivals else 'low_confidence'
        rows.append(_row(f, band, top['box'], top['score'], dict(focusedBoxes=len(focused))))
    return rows


def write_rows(path, arm, policy, rows):
    q.save(Path(path), document(arm, policy, rows), replace=True)
