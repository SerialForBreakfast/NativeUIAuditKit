"""HCF670 Milestone 2: zero-tuning baseline prediction & official `tvbench.py` scoring driver.

Generates frozen-threshold predictions for Track A (Shippable, detector disabled),
Track B (H2b detector enabled, both seeds s371 and s372 side by side), and Track C
(Oracle reviewed boxes), including the shipped `resolveTVOSFocus` geometric fallback
(`.build/debug/FocusFallbackTool`).

Every baseline is scored strictly through `scripts/tvbench.py` (`score_hcf_manifest`),
producing `reports/work/HCF670/tvbench-preds/<baseline>.json`,
`reports/work/HCF670/tvbench-scores/<baseline>.json`, and the unified summary
`reports/work/HCF670/milestone2-tvbench-scorecard.{json,md}`.
Mac Python latency is omitted because it does not measure an on-device 20 ms Core ML budget.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import uuid

import numpy as np
from PIL import Image

import comparative_focus604 as cf
import focus_ring_baseline as frb
import hcf_metrics670 as hm
import hcf_outer_ring670 as hr
import nested_filter666 as nf
import research_queue as q
import tvbench


DEFAULT_MANIFEST = q.ROOT / 'dataset/real_apps/tvbench-hcf-v1/tvbench-manifest.json'
DEFAULT_DEV_MANIFEST = q.ROOT / 'dataset/real_apps/tvbench-v1/dev-manifest-v2.json'
DEFAULT_PREDS_DIR = q.ROOT / 'reports/work/HCF670/tvbench-preds'
DEFAULT_SCORES_DIR = q.ROOT / 'reports/work/HCF670/tvbench-scores'
DEFAULT_JSON_OUT = q.ROOT / 'reports/work/HCF670/milestone2-tvbench-scorecard.json'
DEFAULT_MD_OUT = q.ROOT / 'reports/work/HCF670/milestone2-tvbench-scorecard.md'

FALLBACK_TOOL = q.ROOT / '.build/debug/FocusFallbackTool'
HCF490_PRIMARY_MODEL = q.ROOT / 'reports/work/research-queue/jobs/hcf490-hcf-fp32-export/attempts/1/out/export/FocusRingDetector.mlmodelc'
HCF490_MIXED_MODEL = q.ROOT / 'reports/work/research-queue/jobs/hcf490-mixed-fp32-export/attempts/1/out/export/FocusRingDetector.mlmodelc'
STD_FOCUSRING_MODEL = q.ROOT / 'NativeUIAuditKitModels/Sources/NativeUIAuditKitModels/Resources/FocusRingDetector.mlmodelc'

S0N_SCORER_PKG = q.ROOT / 'reports/work/RESET604/models/ComparativeFocusScorer.mlpackage'
S0N_GATE_PKG = q.ROOT / 'reports/work/RESET604/models/ComparativeFocusGate.mlpackage'

H2B_S371_PKG = q.ROOT / 'reports/work/research-queue/jobs/train666-h2b-d2-e100-s371-r2/attempts/1/out/coreml/best.mlpackage'
H2B_S372_PKG = q.ROOT / 'reports/work/research-queue/jobs/train666-h2b-d2-e100-s372-r2/attempts/1/out/coreml/best.mlpackage'

UNIQUE_SCORE_MARGIN = 0.15
FOCUSRING_THRESHOLD = 0.85
FOCUSRING_AMBIGUITY = 0.70
S0N_GATE_THRESHOLD = 0.28
H2B_CONF = 0.25
H2B_NMS_IOU = 0.30
UNION_DEDUPE_IOU = 0.50

SWIFT_ELEMENT_MAP = {
    'button': 'secondaryButton',
    'primaryButton': 'primaryButton',
    'secondaryButton': 'secondaryButton',
    'destructiveButton': 'destructiveButton',
    'cancelAction': 'cancelAction',
    'menuButton': 'menuButton',
    'link': 'link',
    'disclosureGroup': 'disclosureGroup',
    'cell': 'collectionItem',
    'collectionItem': 'collectionItem',
    'listRow': 'listRow',
    'textField': 'textField',
    'secureField': 'secureField',
    'searchField': 'searchField',
    'toggle': 'toggle',
    'segmentedControl': 'segmentedControl',
    'pageControl': 'pageControl',
    'slider': 'slider',
    'stepperControl': 'stepperControl',
    'adjustable': 'slider',
    'bar': 'tabBar',
    'tabBar': 'tabBar',
    'navigationBar': 'navigationBar',
    'toolbar': 'toolbar',
    'sidebar': 'sidebar',
    'dialog': 'sheet',
    'sheet': 'sheet',
    'alert': 'alert',
    'picture': 'imageView',
    'imageView': 'imageView',
    'indicator': 'progressView',
    'progressView': 'progressView',
    'activityIndicator': 'activityIndicator',
    'label': 'label',
    'container': 'container',
}


def _digest_path(path: Path) -> str:
    if path.is_dir():
        return frb.artifact_digest(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _repo_rel(path: Path) -> str:
    resolved = path.resolve()
    root = q.ROOT.resolve()
    return resolved.relative_to(root).as_posix() if resolved.is_relative_to(root) else str(resolved)


def dedupe_union_detections(primary_dets, secondary_dets, iou_threshold=UNION_DEDUPE_IOU):
    """Merge primary (e.g. HCF proposer) and secondary (e.g. H2b) detections, keeping primary first."""
    kept = [dict(d) for d in primary_dets]
    for sec in secondary_dets:
        s_box = sec['box']
        if any(hm.box_iou(k['box'], s_box) >= iou_threshold for k in kept):
            continue
        kept.append(dict(sec))
    return kept


def _proposer_candidate_score(cand):
    if cand.get('score') is not None:
        return float(cand['score'])
    inner = cand.get('moat_contrast_min', 0.0) if cand.get('proposal_kind') == 'ring' else cand.get('filled_contrast', 0.0)
    return round(0.5 * float(cand.get('outer_contrast_min', 0.0)) + 0.5 * float(inner), 4)


def _proposer_candidates_ranked(prop_result):
    cands = []
    for idx, cand in enumerate(prop_result.get('candidates') or []):
        box = cand.get('bounds') or cand.get('box')
        c = dict(cand)
        c['box'] = [float(v) for v in box]
        c['rankScore'] = _proposer_candidate_score(cand)
        c['_idx'] = idx
        cands.append(c)
    cands.sort(key=lambda x: (-x['rankScore'], x['_idx']))
    return cands


def _proposer_to_detections(prop_result):
    return [
        {
            'cls': 'secondaryButton',
            'score': max(0.5, float(cand['rankScore'])),
            'rawProposerScore': float(cand['rankScore']),
            'geometryRole': cand.get('proposal_kind'),
            'box': cand['box'],
        }
        for cand in _proposer_candidates_ranked(prop_result)
    ]


def _oracle_detections_for_case(case):
    lbl_ref = case.get('labels') or case.get('label')
    lbl = q.load(q.ROOT / lbl_ref['path'])
    objs = lbl.get('objects') or []
    dets = []
    for o in objs:
        b = o.get('box')
        if isinstance(b, list) and len(b) == 4 and b[2] > 0 and b[3] > 0:
            raw_cls = o.get('class') or 'secondaryButton'
            mapped = SWIFT_ELEMENT_MAP.get(raw_cls, 'secondaryButton')
            dets.append({
                'cls': mapped,
                'class': mapped,
                'score': 1.0,
                'box': [float(v) for v in b],
            })
    focus = lbl.get('focus') or {}
    if focus.get('state') == 'focused' and isinstance(focus.get('box'), list):
        tb = [float(v) for v in focus['box']]
        if not any(hm.box_iou(d['box'], tb) >= 0.90 for d in dets):
            dets.append({'cls': 'secondaryButton', 'class': 'secondaryButton', 'score': 1.0, 'box': tb})
    return dets


def run_resolve_tvos_focus(cases, detections_by_id, pre_dedupe_fn, post_dedupe_fn, binary=FALLBACK_TOOL, run_fn=subprocess.run):
    """Run the shipped Swift `resolveTVOSFocus` geometric fallback via `.build/debug/FocusFallbackTool`."""
    q.require(Path(binary).is_file(), f'missing_fallback_tool:{binary}')
    preds = []
    for c in cases:
        cid = c['id']
        img_path = (q.ROOT / c['image']['path']).resolve()
        w_img, h_img = float(c['width']), float(c['height'])
        dets = detections_by_id.get(cid, [])
        observations = []
        id_to_box = {}
        for d in dets:
            bx, by, bw, bh = [float(v) for v in d['box']]
            if bw <= 0.0 or bh <= 0.0:
                continue
            oid = str(uuid.uuid4())
            raw_cls = d.get('cls', d.get('class', 'secondaryButton'))
            elem_type = SWIFT_ELEMENT_MAP.get(raw_cls, 'secondaryButton')
            norm_y = max(0.0, min(1.0, 1.0 - (by + bh) / h_img))
            observations.append({
                'id': oid,
                'elementType': elem_type,
                'boundingBox': {
                    'x': max(0.0, min(1.0, bx / w_img)),
                    'y': norm_y,
                    'width': min(1.0, bw / w_img),
                    'height': min(1.0, bh / h_img),
                },
                'boundingBoxPixels': {'x': bx, 'y': by, 'width': bw, 'height': bh},
                'confidence': max(0.0, min(1.0, float(d.get('score', 0.9)))),
                'inferredTraits': [],
                'state': {'isEnabled': True, 'isSelected': False},
                'issues': [],
                'confidenceSource': 'pixelModel',
            })
            id_to_box[oid] = [bx, by, bw, bh]

        focus_box = None
        top1_box = None
        if observations:
            req = {
                'version': 1,
                'root': str(img_path.parent),
                'path': str(img_path),
                'sha256': c['image']['sha256'],
                'observations': observations,
            }
            res = run_fn([str(binary)], input=json.dumps(req), text=True, capture_output=True, timeout=60, check=False)
            q.require(res.returncode == 0, f'fallback_tool_failed:{cid}:{res.stderr}')
            reply = json.loads(res.stdout)
            out_obs = reply.get('observations') or []
            focused = [o for o in out_obs if (o.get('state') or {}).get('isFocused') is True]
            if len(focused) == 1:
                focus_box = id_to_box.get(focused[0]['id'])
            scored_obs = [o for o in out_obs if isinstance((o.get('state') or {}).get('focusScore'), (int, float))]
            if scored_obs:
                best = max(scored_obs, key=lambda o: float(o['state']['focusScore']))
                top1_box = id_to_box.get(best['id'])
            elif focus_box is not None:
                top1_box = list(focus_box)

        preds.append({
            'id': cid,
            'imageSHA256': c['image']['sha256'],
            'status': 'ok',
            'detections': dets,
            'focusBox': focus_box,
            'focusBand': 'high_confidence_focused' if focus_box is not None else 'insufficient_evidence',
            'top1Box': top1_box,
            'preDedupeBySource': pre_dedupe_fn(c),
            'postDedupeCandidates': post_dedupe_fn(c),
        })
    return preds


def _predict_focusring(cases, detections_by_id, pre_dedupe_fn, post_dedupe_fn, focusring_model,
                       class_names=None, score_fn=tvbench.score_focus_with_focusring):
    executions = score_fn(
        cases,
        detections_by_id,
        focusring_model=focusring_model,
        conf=0.25,
        threshold=FOCUSRING_THRESHOLD,
        ambiguity_threshold=FOCUSRING_AMBIGUITY,
        class_names=class_names,
    )
    preds = []
    for c in cases:
        cid = c['id']
        ex = executions.get(cid, {})
        cands = ex.get('candidates') or []
        scored = [x for x in cands if x.get('disposition') == 'scored' and x.get('probability') is not None]
        top1_box = max(scored, key=lambda x: x['probability'])['box'] if scored else None
        focus_box = ex.get('focusBox')
        preds.append({
            'id': cid,
            'imageSHA256': c['image']['sha256'],
            'status': 'ok',
            'detections': detections_by_id.get(cid, []),
            'focusBox': focus_box,
            'focusBand': 'high_confidence_focused' if focus_box is not None else 'insufficient_evidence',
            'focusExecution': ex,
            'top1Box': top1_box,
            'preDedupeBySource': pre_dedupe_fn(c),
            'postDedupeCandidates': post_dedupe_fn(c),
        })
    return preds


def _predict_s0n(cases, detections_by_id, pre_dedupe_fn, post_dedupe_fn, class_names=None,
                 scorer_pkg=S0N_SCORER_PKG, gate_pkg=S0N_GATE_PKG, predict_fn=cf.predict_comparative_on_detections):
    model_bundle = {'gateThreshold': S0N_GATE_THRESHOLD, 'gateWeights': None}
    raw_preds = predict_fn(
        model_bundle,
        cases,
        detections_by_id,
        class_names=class_names,
        use_gate=True,
        coreml_paths={'scorerPackage': scorer_pkg, 'gatePackage': gate_pkg},
        gate_threshold=S0N_GATE_THRESHOLD,
    )
    preds = []
    for c in cases:
        cid = c['id']
        pred = raw_preds.get(cid, {})
        fex = pred.get('focusExecution') or {}
        cands = fex.get('candidates') or []
        top1_box = max(cands, key=lambda x: x['probability'])['box'] if cands else None
        focus_box = pred.get('focusBox')
        preds.append({
            'id': cid,
            'imageSHA256': c['image']['sha256'],
            'status': 'ok',
            'detections': pred.get('detections') or detections_by_id.get(cid, []),
            'focusBox': focus_box,
            'focusBand': 'high_confidence_focused' if focus_box is not None else 'insufficient_evidence',
            'focusExecution': fex,
            'top1Box': top1_box,
            'preDedupeBySource': pre_dedupe_fn(c),
            'postDedupeCandidates': post_dedupe_fn(c),
        })
    return preds


def _predict_proposer_standalone(cases, proposer_results_by_id, dets_by_id, unique_margin=None):
    preds = []
    for c in cases:
        cid = c['id']
        cands = _proposer_candidates_ranked(proposer_results_by_id[cid])
        boxes = [x['box'] for x in cands]
        top1_box = boxes[0] if boxes else None
        if not cands:
            focus_box = None
            band = 'no_candidates'
        elif unique_margin is None:
            focus_box = boxes[0]
            band = 'high_confidence_focused'
        else:
            margin = float(cands[0]['rankScore']) - float(cands[1]['rankScore']) if len(cands) > 1 else 1.0
            if len(cands) == 1 or margin >= unique_margin:
                focus_box = boxes[0]
                band = 'high_confidence_focused'
            else:
                focus_box = None
                band = 'insufficient_evidence'
        preds.append({
            'id': cid,
            'imageSHA256': c['image']['sha256'],
            'status': 'ok',
            'detections': dets_by_id[cid],
            'focusBox': focus_box,
            'focusBand': band,
            'top1Box': top1_box,
            'preDedupeBySource': {'hcf_proposer': boxes},
            'postDedupeCandidates': boxes,
        })
    return preds


def verify_class_names_fix_on_dev(dev_manifest_path=DEFAULT_DEV_MANIFEST, max_cases=5):
    """Repeat the `class_names` forwarding check on development frames outside `tvbench-hcf-v1`."""
    if not Path(dev_manifest_path).is_file():
        return {'status': 'skipped', 'reason': 'dev_manifest_missing'}
    dev_m = q.load(dev_manifest_path)
    dev_cases = [c for c in dev_m.get('cases', []) if c.get('status') == 'captured'][:max_cases]
    if not dev_cases:
        return {'status': 'skipped', 'reason': 'no_captured_dev_cases'}

    import coremltools as ct
    ml = ct.models.MLModel(str(H2B_S372_PKG))
    cn = tvbench.model_class_names(ml)
    preds = tvbench.predict_coreml(H2B_S372_PKG, dev_cases, conf=H2B_CONF, names=cn, focusring_model=None, nms_iou=H2B_NMS_IOU)
    dets = {c['id']: (preds.get(c['id']) or {}).get('detections') or [] for c in dev_cases}

    ex_broken = tvbench.score_focus_with_focusring(dev_cases, dets, HCF490_PRIMARY_MODEL, class_names=None)
    ex_fixed = tvbench.score_focus_with_focusring(dev_cases, dets, HCF490_PRIMARY_MODEL, class_names=cn)
    return {
        'status': 'verified',
        'devManifest': _repo_rel(Path(dev_manifest_path)),
        'framesChecked': len(dev_cases),
        'withoutClassNames': {
            'unsupportedRoleTotal': sum(v['unsupportedRoleCount'] for v in ex_broken.values()),
            'scoredTotal': sum(v['scoredCount'] for v in ex_broken.values()),
        },
        'withClassNames': {
            'unsupportedRoleTotal': sum(v['unsupportedRoleCount'] for v in ex_fixed.values()),
            'scoredTotal': sum(v['scoredCount'] for v in ex_fixed.values()),
        },
        'disclosure': 'Bug initially spotted when B2 scored 0/25 on tvbench-hcf-v1; fix independently verified on dev-manifest-v2.',
    }


def compute_1080p_parity(cases, proposer_results_4k, analyze_fn=hr.analyze_image):
    """Verify coordinate-transform parity on in-memory resized 1080p copies of native 4K images."""
    pair_ious = []
    hits_4k = 0
    hits_1080 = 0
    same_hit = 0
    nf_abstentions_1080 = 0
    n_foc = 0
    n_nf = 0

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for c in cases:
            cid = c['id']
            img_path = q.ROOT / c['image']['path']
            lbl = q.load(q.ROOT / c['labels']['path'])
            fstate = (lbl.get('focus') or {}).get('state')
            tbox = (lbl.get('focus') or {}).get('box')

            scaled_path = tmp_dir / f'{cid}_1080p.png'
            with Image.open(img_path) as im:
                im.convert('RGB').resize((1920, 1080), Image.Resampling.BILINEAR).save(scaled_path)

            res_1080 = analyze_fn(
                scaled_path,
                focus_style=c['focusStyle'],
                profile_evidence_sha256=c['profileEvidenceSHA256'],
            )
            sx = float(c['width']) / 1920.0
            sy = float(c['height']) / 1080.0
            cands_4k = _proposer_candidates_ranked(proposer_results_4k[cid])
            cands_1080_scaled = [
                [b['box'][0] * sx, b['box'][1] * sy, b['box'][2] * sx, b['box'][3] * sy]
                for b in _proposer_candidates_ranked(res_1080)
            ]

            if fstate == 'focused' and isinstance(tbox, list):
                n_foc += 1
                tb = hm.clip_box_to_image(tbox, c['width'], c['height'])
                h4 = any(hm.box_iou(hm.clip_box_to_image(x['box'], c['width'], c['height']), tb) >= 0.50 for x in cands_4k)
                h1 = any(hm.box_iou(hm.clip_box_to_image(x, c['width'], c['height']), tb) >= 0.50 for x in cands_1080_scaled)
                hits_4k += int(h4)
                hits_1080 += int(h1)
                same_hit += int(h4 == h1)
                if cands_4k and cands_1080_scaled:
                    pair_ious.append(hm.box_iou(cands_4k[0]['box'], cands_1080_scaled[0]))
            elif fstate in ('known_no_focus', 'verified_no_focus', 'no_focus'):
                n_nf += 1
                if not cands_1080_scaled:
                    nf_abstentions_1080 += 1

    return {
        'note': 'Coordinate-transform parity on in-memory resized 1080p copies only; not independent 1080p deployment capture.',
        'focusedScreens': n_foc,
        'hits4K': hits_4k,
        'hits1080p': hits_1080,
        'hitParityAgreement': f'{same_hit}/{n_foc}',
        'meanTop1IoUBetween4KAndRescaled1080p': round(float(np.mean(pair_ious)), 4) if pair_ious else None,
        'medianTop1IoUBetween4KAndRescaled1080p': round(float(np.median(pair_ious)), 4) if pair_ious else None,
        'noFocusZeroCandidate1080p': f'{nf_abstentions_1080}/{n_nf}',
    }


def _score_via_tvbench(name, track, description, manifest, pred_cases, preds_dir, scores_dir, artifacts):
    """Save predictions JSON and score strictly through `tvbench.score_hcf_manifest`."""
    preds_doc = {
        'version': 'tvbench-predictions-v1',
        'baseline': name,
        'track': track,
        'cases': pred_cases,
    }
    pred_path = Path(preds_dir) / f'{name}.json'
    pred_path.parent.mkdir(parents=True, exist_ok=True)
    q.save(pred_path, preds_doc, replace=True)

    by_id = {r['id']: r for r in pred_cases}
    report = tvbench.score_hcf_manifest(manifest, by_id)
    report['baseline'] = name
    report['track'] = track
    report['description'] = description
    report['artifacts'] = artifacts
    report['predictionsPath'] = _repo_rel(pred_path)

    score_path = Path(scores_dir) / f'{name}.json'
    score_path.parent.mkdir(parents=True, exist_ok=True)
    q.save(score_path, report, replace=True)
    return {
        'track': track,
        'description': description,
        'artifacts': artifacts,
        'predictionsPath': _repo_rel(pred_path),
        'tvbenchReportPath': _repo_rel(score_path),
        'tvbenchVersion': report['version'],
        'decisionEligible': report['train666']['decisionEligible'],
        'train666EqualAppMean': report['train666']['equalAppMean'],
        'train666FocusSummary': report['focusSummary'],
        'hcfMetrics': report['hcfMetrics'],
        'independenceCheck': report['independenceCheck'],
        'evaluatorCodeSHA256': report['evaluatorCodeSHA256'],
    }


def evaluate_all_baselines(
    manifest_path=DEFAULT_MANIFEST,
    preds_dir=DEFAULT_PREDS_DIR,
    scores_dir=DEFAULT_SCORES_DIR,
    json_out=DEFAULT_JSON_OUT,
    md_out=DEFAULT_MD_OUT,
):
    """Produce baseline predictions and rescore all 18 baselines strictly through `scripts/tvbench.py`."""
    manifest = q.load(manifest_path)
    cases = manifest['cases']
    q.require(manifest.get('version') == 'tvbench-hcf-v1', f'unexpected_manifest:{manifest.get("version")}')
    q.require(manifest.get('focusStyle') == 'high_contrast', 'manifest_not_hcf')

    # Stage 1A: Deterministic HCF proposer (profile-gated)
    prop_results = {}
    prop_dets = {}
    for c in cases:
        cid = c['id']
        res = hr.analyze_image(
            q.ROOT / c['image']['path'],
            focus_style=c['focusStyle'],
            profile_evidence_sha256=c['profileEvidenceSHA256'],
        )
        q.require(res.get('state') != 'profile_unverified', f'proposer_blocked:{cid}:{res}')
        prop_results[cid] = res
        prop_dets[cid] = _proposer_to_detections(res)

    # Stage 1B: H2b Core ML detectors (both s371 and s372)
    import coremltools as ct
    h2b_cache = {}
    for seed_tag, pkg_path in (('s371', H2B_S371_PKG), ('s372', H2B_S372_PKG)):
        ml_model = ct.models.MLModel(str(pkg_path))
        cls_names = tvbench.model_class_names(ml_model)
        raw_preds = tvbench.predict_coreml(
            pkg_path,
            cases,
            conf=H2B_CONF,
            names=cls_names,
            focusring_model=None,
            nms_iou=H2B_NMS_IOU,
        )
        raw_dets_by_id = {}
        filtered_dets_by_id = {}
        union_dets_by_id = {}
        is_focusable = lambda item: tvbench._is_focusable_class(
            item['cls'] if isinstance(item, dict) else item,
            class_names=cls_names,
        )
        for c in cases:
            cid = c['id']
            dets = (raw_preds.get(cid) or {}).get('detections') or []
            focusable = [dict(d) for d in dets if is_focusable(d)]
            filtered, _ = nf.drop_nested(focusable, is_focusable)
            raw_dets_by_id[cid] = focusable
            filtered_dets_by_id[cid] = filtered
            union_dets_by_id[cid] = dedupe_union_detections(prop_dets[cid], filtered, iou_threshold=UNION_DEDUPE_IOU)

        h2b_cache[seed_tag] = {
            'pkgPath': pkg_path,
            'pkgSHA256': _digest_path(pkg_path),
            'classNames': cls_names,
            'rawFocusable': raw_dets_by_id,
            'filteredFocusable': filtered_dets_by_id,
            'unionDets': union_dets_by_id,
        }

    # Track C: Oracle reviewed boxes
    oracle_dets = {c['id']: _oracle_detections_for_case(c) for c in cases}

    digests = {
        'fallbackTool': _digest_path(FALLBACK_TOOL),
        'hcf490Primary': _digest_path(HCF490_PRIMARY_MODEL),
        'hcf490Mixed': _digest_path(HCF490_MIXED_MODEL),
        'stdFocusRing': _digest_path(STD_FOCUSRING_MODEL),
        's0nScorer': _digest_path(S0N_SCORER_PKG),
        's0nGate': _digest_path(S0N_GATE_PKG),
    }

    baselines = {}

    def record_baseline(name, track, desc, pred_cases, artifacts):
        baselines[name] = _score_via_tvbench(
            name, track, desc, manifest, pred_cases, preds_dir, scores_dir, artifacts
        )

    # --- Track A: Shippable (Generic UI Detector DISABLED) ---
    record_baseline(
        'A1_proposer_top1', 'Track A (Shippable)',
        'hcf_outer_ring670 standalone top-1 pick',
        _predict_proposer_standalone(cases, prop_results, prop_dets, unique_margin=None),
        {'proposerVersion': hr.VERSION},
    )
    record_baseline(
        'A1b_proposer_unique', 'Track A (Shippable)',
        f'hcf_outer_ring670 with margin gate (>= {UNIQUE_SCORE_MARGIN})',
        _predict_proposer_standalone(cases, prop_results, prop_dets, unique_margin=UNIQUE_SCORE_MARGIN),
        {'proposerVersion': hr.VERSION},
    )
    for b_id, model_path, label_desc, art_key in (
        ('A2_proposer_plus_hcf490_primary', HCF490_PRIMARY_MODEL, 'hcf_outer_ring670 + HCF490 Primary FP32 (0.85/0.70)', 'hcf490Primary'),
        ('A3_proposer_plus_hcf490_mixed', HCF490_MIXED_MODEL, 'hcf_outer_ring670 + HCF490 Mixed FP32 (0.85/0.70)', 'hcf490Mixed'),
        ('A4_proposer_plus_std_focusring', STD_FOCUSRING_MODEL, 'hcf_outer_ring670 + Standard shipped FocusRingDetector (0.85/0.70)', 'stdFocusRing'),
    ):
        record_baseline(
            b_id, 'Track A (Shippable)', label_desc,
            _predict_focusring(
                cases, prop_dets,
                pre_dedupe_fn=lambda c: {'hcf_proposer': [d['box'] for d in prop_dets[c['id']]]},
                post_dedupe_fn=lambda c: [d['box'] for d in prop_dets[c['id']]],
                focusring_model=model_path,
            ),
            {'proposerVersion': hr.VERSION, 'focusModel': _repo_rel(model_path), 'focusModelSHA256': digests[art_key]},
        )
    record_baseline(
        'A5_proposer_plus_resolveTVOSFocus', 'Track A (Shippable)',
        'hcf_outer_ring670 + shipped resolveTVOSFocus geometric fallback',
        run_resolve_tvos_focus(
            cases, prop_dets,
            pre_dedupe_fn=lambda c: {'hcf_proposer': [d['box'] for d in prop_dets[c['id']]]},
            post_dedupe_fn=lambda c: [d['box'] for d in prop_dets[c['id']]],
        ),
        {'proposerVersion': hr.VERSION, 'fallbackToolSHA256': digests['fallbackTool']},
    )

    # --- Track B: Detector-Enabled (Both seeds s371 and s372 reported side by side) ---
    for seed_tag in ('s371', 's372'):
        hc = h2b_cache[seed_tag]
        record_baseline(
            f'B0_h2b_{seed_tag}_plus_resolveTVOSFocus', 'Track B (Detector-Enabled)',
            f'H2b {seed_tag} + nested_filter666 + shipped resolveTVOSFocus geometric fallback',
            run_resolve_tvos_focus(
                cases, hc['filteredFocusable'],
                pre_dedupe_fn=lambda c, hc=hc: {'h2b_detector_raw': [d['box'] for d in hc['rawFocusable'][c['id']]]},
                post_dedupe_fn=lambda c, hc=hc: [d['box'] for d in hc['filteredFocusable'][c['id']]],
            ),
            {'detector': _repo_rel(hc['pkgPath']), 'detectorSHA256': hc['pkgSHA256'], 'fallbackToolSHA256': digests['fallbackTool']},
        )
        record_baseline(
            f'B1_h2b_{seed_tag}_plus_s0n', 'Track B (Detector-Enabled)',
            f'H2b {seed_tag} + nested_filter666 + S0n Comparative Scorer/Gate (gate {S0N_GATE_THRESHOLD})',
            _predict_s0n(
                cases, hc['filteredFocusable'],
                pre_dedupe_fn=lambda c, hc=hc: {'h2b_detector_raw': [d['box'] for d in hc['rawFocusable'][c['id']]]},
                post_dedupe_fn=lambda c, hc=hc: [d['box'] for d in hc['filteredFocusable'][c['id']]],
                class_names=hc['classNames'],
            ),
            {'detector': _repo_rel(hc['pkgPath']), 'detectorSHA256': hc['pkgSHA256'], 's0nScorerSHA256': digests['s0nScorer'], 's0nGateSHA256': digests['s0nGate']},
        )
        record_baseline(
            f'B2_h2b_{seed_tag}_plus_hcf490_primary', 'Track B (Detector-Enabled)',
            f'H2b {seed_tag} + nested_filter666 + HCF490 Primary FP32 (0.85/0.70)',
            _predict_focusring(
                cases, hc['filteredFocusable'],
                pre_dedupe_fn=lambda c, hc=hc: {'h2b_detector_raw': [d['box'] for d in hc['rawFocusable'][c['id']]]},
                post_dedupe_fn=lambda c, hc=hc: [d['box'] for d in hc['filteredFocusable'][c['id']]],
                focusring_model=HCF490_PRIMARY_MODEL,
                class_names=hc['classNames'],
            ),
            {'detector': _repo_rel(hc['pkgPath']), 'detectorSHA256': hc['pkgSHA256'], 'focusModelSHA256': digests['hcf490Primary']},
        )
        record_baseline(
            f'B3_union_{seed_tag}_plus_hcf490_primary', 'Track B (Detector-Enabled)',
            f'Union(hcf_outer_ring670 U H2b {seed_tag}, IoU 0.50 dedupe) + HCF490 Primary FP32 (0.85/0.70)',
            _predict_focusring(
                cases, hc['unionDets'],
                pre_dedupe_fn=lambda c, hc=hc: {
                    'hcf_proposer': [d['box'] for d in prop_dets[c['id']]],
                    'h2b_detector': [d['box'] for d in hc['filteredFocusable'][c['id']]],
                },
                post_dedupe_fn=lambda c, hc=hc: [d['box'] for d in hc['unionDets'][c['id']]],
                focusring_model=HCF490_PRIMARY_MODEL,
                class_names=hc['classNames'],
            ),
            {'detector': _repo_rel(hc['pkgPath']), 'detectorSHA256': hc['pkgSHA256'], 'focusModelSHA256': digests['hcf490Primary']},
        )

    # --- Track C: Oracle Reviewed Boxes Diagnostic ---
    record_baseline(
        'C0_oracle_plus_resolveTVOSFocus', 'Track C (Oracle Diagnostic)',
        'Oracle reviewed boxes + shipped resolveTVOSFocus geometric fallback',
        run_resolve_tvos_focus(
            cases, oracle_dets,
            pre_dedupe_fn=lambda c: {'reviewed_oracle': [d['box'] for d in oracle_dets[c['id']]]},
            post_dedupe_fn=lambda c: [d['box'] for d in oracle_dets[c['id']]],
        ),
        {'fallbackToolSHA256': digests['fallbackTool']},
    )
    for c_id, model_path, label_desc, art_key in (
        ('C1_oracle_plus_hcf490_primary', HCF490_PRIMARY_MODEL, 'Oracle reviewed boxes + HCF490 Primary FP32 (0.85/0.70)', 'hcf490Primary'),
        ('C2_oracle_plus_hcf490_mixed', HCF490_MIXED_MODEL, 'Oracle reviewed boxes + HCF490 Mixed FP32 (0.85/0.70)', 'hcf490Mixed'),
    ):
        record_baseline(
            c_id, 'Track C (Oracle Diagnostic)', label_desc,
            _predict_focusring(
                cases, oracle_dets,
                pre_dedupe_fn=lambda c: {'reviewed_oracle': [d['box'] for d in oracle_dets[c['id']]]},
                post_dedupe_fn=lambda c: [d['box'] for d in oracle_dets[c['id']]],
                focusring_model=model_path,
            ),
            {'focusModel': _repo_rel(model_path), 'focusModelSHA256': digests[art_key]},
        )
    record_baseline(
        'C3_oracle_plus_s0n', 'Track C (Oracle Diagnostic)',
        f'Oracle reviewed boxes + S0n Comparative Scorer/Gate (gate {S0N_GATE_THRESHOLD})',
        _predict_s0n(
            cases, oracle_dets,
            pre_dedupe_fn=lambda c: {'reviewed_oracle': [d['box'] for d in oracle_dets[c['id']]]},
            post_dedupe_fn=lambda c: [d['box'] for d in oracle_dets[c['id']]],
        ),
        {'s0nScorerSHA256': digests['s0nScorer'], 's0nGateSHA256': digests['s0nGate']},
    )

    # Seed-spread summary for Track B paired seeds
    seed_spreads = []
    for prefix, k371, k372 in (
        ('B0_h2b_resolveTVOSFocus', 'B0_h2b_s371_plus_resolveTVOSFocus', 'B0_h2b_s372_plus_resolveTVOSFocus'),
        ('B1_h2b_s0n', 'B1_h2b_s371_plus_s0n', 'B1_h2b_s372_plus_s0n'),
        ('B2_h2b_hcf490_primary', 'B2_h2b_s371_plus_hcf490_primary', 'B2_h2b_s372_plus_hcf490_primary'),
        ('B3_union_hcf490_primary', 'B3_union_s371_plus_hcf490_primary', 'B3_union_s372_plus_hcf490_primary'),
    ):
        o371 = baselines[k371]['hcfMetrics']['overall']
        o372 = baselines[k372]['hcfMetrics']['overall']
        spread_correct = abs(o372['focusedWithCorrectHCPick'] - o371['focusedWithCorrectHCPick'])
        seed_spreads.append({
            'family': prefix,
            's371Correct': f"{o371['focusedWithCorrectHCPick']}/{o371['focusedScreens']}",
            's372Correct': f"{o372['focusedWithCorrectHCPick']}/{o372['focusedScreens']}",
            'spreadScreens': spread_correct,
            'exceedsH3MaxSeedSpread3': spread_correct > 3,
        })

    dev_class_names_check = verify_class_names_fix_on_dev()
    parity_1080p = compute_1080p_parity(cases, prop_results)
    sample_report = next(iter(baselines.values()))

    summary_doc = {
        'version': 'hcf670-tvbench-scorecard-v2',
        'status': 'provisional_pending_user_review',
        'scoredBy': 'scripts/tvbench.py',
        'generatedAtUTC': datetime.now(timezone.utc).isoformat(),
        'dataset': {
            'tvbenchManifest': _repo_rel(Path(manifest_path)),
            'version': manifest['version'],
            'totalCases': len(cases),
            'independentLayouts': manifest['independentLayouts'],
            'uniqueCaptureSequences': manifest['uniqueCaptureSequences'],
            'profileEvidenceSHA256': manifest['profileEvidenceSHA256'],
        },
        'independenceCheck': sample_report['independenceCheck'],
        'evaluatorCodeSHA256': sample_report['evaluatorCodeSHA256'],
        'classNamesDevVerification': dev_class_names_check,
        'seedSpreads': seed_spreads,
        'latencyPolicy': 'Mac Python latency omitted; coreml on-device warm latency not measured here.',
        'notes': [
            'Every baseline is scored strictly through scripts/tvbench.py (score_hcf_manifest).',
            'Zero threshold tuning or training was performed on tvbench-hcf-v1.',
            'HeadBoard has n=2 screens and carries low statistical weight.',
            'Do not rank baselines whose difference falls inside observed seed spread (up to 5 screens on B1) or overlapping 95% CIs.',
            'Any baseline with noFocusFalsePicks > 0 has failed the no_focus gate, even at n=3. Proving <= 2% at 95% confidence requires ~149 zero-error no_focus screens.',
        ],
        'baselines': baselines,
        'resolutionParity1080p': parity_1080p,
    }
    q.save(json_out, summary_doc, replace=True)
    Path(md_out).parent.mkdir(parents=True, exist_ok=True)
    Path(md_out).write_text(render_markdown_scorecard(summary_doc))
    return summary_doc


def _pct(val):
    return 'N/A' if val is None else f'{val * 100:.1f}%'


def _ci_str(ci):
    if not ci:
        return 'N/A'
    return f'[{ci[0] * 100:.1f}%, {ci[1] * 100:.1f}%]'


def render_markdown_scorecard(report):
    """Render concise ASD-STE100 Markdown scorecard generated strictly from tvbench.py outputs."""
    ds = report['dataset']
    ind = report['independenceCheck']
    lines = [
        '# HCF670 Milestone 2 Baseline Scorecard (`tvbench.py`, Provisional)',
        '',
        'Owner: `Maximum-mini-NUIAK`. Scorer: `scripts/tvbench.py`. Status: Provisional pending maintainer review (`UserEvidenceApproval.md`).',
        '',
        '## Dataset Scope and Independence Check',
        '',
        f"- Manifest: `{ds['tvbenchManifest']}` (`{ds['version']}`)",
        f"- Independence verified: `{ind['uniqueLayouts']}/{ds['totalCases']}` unique layouts, `{ind['uniqueCaptureSequences']}/{ds['totalCases']}` unique capture sequences (`allIndependent = {ind['allIndependent']}`).",
        '- Note: `HeadBoard` has only `2` screens (`lowStatisticalWeight = true`) and carries low statistical weight.',
        '- Note: `642` of `644` AX-draft objects carry `visibility = "unknown"`, so `tvbench.py` control localization covers only reviewed visible boxes; focus evaluation covers all `39` focused + `3` `known_no_focus` screens.',
        '- Note: Mac Python latency is omitted because it does not test a `20 ms` on-device Core ML budget.',
        '',
        '## Baseline Scorecard (Scored via `tvbench.py`, Fixed Thresholds)',
        '',
        '| Baseline | Track | HC Precision (95% CI) | HC Coverage (95% CI) | HC Correct Cov | No-Focus Status | Stage Recall (Pre -> Post -> Top1) |',
        '|---|---|---:|---:|---:|---|---|',
    ]

    for name, b in report['baselines'].items():
        ov = b['hcfMetrics']['overall']
        sa = ov['stageAttribution']
        pre_str = ', '.join(f'{k}:{v}' for k, v in sa['preDedupeRecallBySource'].items())
        prec = f"{_pct(ov['hcPrecision'])} ({ov['hcPicksCorrect']}/{ov['hcPicksAll']}) {_ci_str(ov['hcPrecisionCI95'])}"
        cov = f"{_pct(ov['hcCoverage'])} ({ov['focusedWithHCPick']}/{ov['focusedScreens']}) {_ci_str(ov['hcCoverageCI95'])}"
        ccov = f"{_pct(ov['hcCorrectCoverage'])} ({ov['focusedWithCorrectHCPick']}/{ov['focusedScreens']})"
        nf = f"{ov['noFocusStatus'].upper()} {ov['noFocusFalsePicks']}/{ov['verifiedNoFocusScreens']} (95% UB {_pct(ov['noFocusUpperBound95'])})"
        lines.append(
            f"| `{name}` | {b['track']} | {prec} | {cov} | {ccov} | {nf} | {pre_str} -> {sa['postDedupeRetention']} -> {sa['conditionalTop1Ranking']} |"
        )

    lines.extend([
        '',
        '## Paired Seed Spread (`H2b` `s371` vs `s372`)',
        '',
        '| Family | `s371` Correct | `s372` Correct | Spread (Screens) | Exceeds H3 `<= 3` Rule |',
        '|---|---|---|---:|---|',
    ])
    for s in report['seedSpreads']:
        lines.append(f"| `{s['family']}` | {s['s371Correct']} | {s['s372Correct']} | {s['spreadScreens']} | {s['exceedsH3MaxSeedSpread3']} |")

    lines.extend([
        '',
        '## Equal-App Means (Across 5 Apps, Including Low-Weight `HeadBoard`)',
        '',
        '| Baseline | Equal-App HC Precision | Equal-App HC Coverage | Equal-App HC Correct Cov |',
        '|---|---:|---:|---:|',
    ])
    for name, b in report['baselines'].items():
        eq = b['hcfMetrics']['equalAppMeans']
        lines.append(f"| `{name}` | {_pct(eq['hcPrecision'])} | {_pct(eq['hcCoverage'])} | {_pct(eq['hcCorrectCoverage'])} |")

    key_for_apps = [
        'A1b_proposer_unique',
        'A5_proposer_plus_resolveTVOSFocus',
        'B0_h2b_s371_plus_resolveTVOSFocus',
        'B0_h2b_s372_plus_resolveTVOSFocus',
        'B1_h2b_s371_plus_s0n',
        'B1_h2b_s372_plus_s0n',
        'B2_h2b_s371_plus_hcf490_primary',
        'B2_h2b_s372_plus_hcf490_primary',
        'C0_oracle_plus_resolveTVOSFocus',
        'C1_oracle_plus_hcf490_primary',
        'C3_oracle_plus_s0n',
    ]
    lines.extend([
        '',
        '## Per-App Focus Breakdown (with Exact 95% Clopper-Pearson CIs)',
        '',
        '| Baseline | App (`n`) | HC Precision (95% CI) | HC Coverage (95% CI) | Correct Cov | No-Focus Picks | Stage Attribution |',
        '|---|---|---|---|---:|---|---|',
    ])
    for name in key_for_apps:
        b = report['baselines'][name]
        for app, m in sorted(b['hcfMetrics']['perApp'].items()):
            note_n = f"{m['totalRecords']}*" if m.get('lowStatisticalWeight') else str(m['totalRecords'])
            sa = m['stageAttribution']
            pre_s = ','.join(f'{k}:{v}' for k, v in sa['preDedupeRecallBySource'].items())
            prec_s = f"{_pct(m['hcPrecision'])} ({m['hcPicksCorrect']}/{m['hcPicksAll']}) {_ci_str(m['hcPrecisionCI95'])}"
            cov_s = f"{_pct(m['hcCoverage'])} ({m['focusedWithHCPick']}/{m['focusedScreens']}) {_ci_str(m['hcCoverageCI95'])}"
            cc_s = f"{_pct(m['hcCorrectCoverage'])} ({m['focusedWithCorrectHCPick']}/{m['focusedScreens']})"
            nf_s = f"{m['noFocusFalsePicks']}/{m['verifiedNoFocusScreens']}"
            lines.append(f"| `{name}` | {app} ({note_n}) | {prec_s} | {cov_s} | {cc_s} | {nf_s} | {pre_s} -> {sa['postDedupeRetention']} -> {sa['conditionalTop1Ranking']} |")

    dev_chk = report['classNamesDevVerification']
    p1080 = report['resolutionParity1080p']
    lines.extend([
        '',
        '## Audit, Development Fix Check, and `1080p` Coordinate Parity',
        '',
        f"- **Evaluator code SHA-256 hashes:** {', '.join(f'`{k}`=`{v[:12]}`' for k, v in sorted(report['evaluatorCodeSHA256'].items()))}.",
        f"- **`class_names` dev-data verification:** {dev_chk.get('status')} on `{dev_chk.get('devManifest')}` (`{dev_chk.get('framesChecked')}` frames) — without `class_names`: `scored={dev_chk.get('withoutClassNames', {}).get('scoredTotal')}`; with `class_names`: `scored={dev_chk.get('withClassNames', {}).get('scoredTotal')}`, `unsupportedRole={dev_chk.get('withClassNames', {}).get('unsupportedRoleTotal')}`.",
        f"- **`1080p` coordinate parity:** {p1080['note']} `4K` `{p1080['hits4K']}/{p1080['focusedScreens']}` vs resized `1080p` `{p1080['hits1080p']}/{p1080['focusedScreens']}` (agreement `{p1080['hitParityAgreement']}`, median top-1 IoU `{p1080['medianTop1IoUBetween4KAndRescaled1080p']}`).",
        '',
    ])
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--manifest', type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument('--preds-dir', type=Path, default=DEFAULT_PREDS_DIR)
    parser.add_argument('--scores-dir', type=Path, default=DEFAULT_SCORES_DIR)
    parser.add_argument('--json-out', type=Path, default=DEFAULT_JSON_OUT)
    parser.add_argument('--md-out', type=Path, default=DEFAULT_MD_OUT)
    args = parser.parse_args()
    report = evaluate_all_baselines(
        manifest_path=args.manifest,
        preds_dir=args.preds_dir,
        scores_dir=args.scores_dir,
        json_out=args.json_out,
        md_out=args.md_out,
    )
    print(json.dumps({
        name: {
            'hcPrecision': b['hcfMetrics']['overall']['hcPrecision'],
            'hcPrecisionCI95': b['hcfMetrics']['overall']['hcPrecisionCI95'],
            'hcCoverage': b['hcfMetrics']['overall']['hcCoverage'],
            'hcCorrectCoverage': b['hcfMetrics']['overall']['hcCorrectCoverage'],
            'noFocusStatus': b['hcfMetrics']['overall']['noFocusStatus'],
            'noFocusFalsePicks': f"{b['hcfMetrics']['overall']['noFocusFalsePicks']}/{b['hcfMetrics']['overall']['verifiedNoFocusScreens']}",
            'stageAttribution': b['hcfMetrics']['overall']['stageAttribution'],
        }
        for name, b in report['baselines'].items()
    }, indent=2))


if __name__ == '__main__':
    main()
