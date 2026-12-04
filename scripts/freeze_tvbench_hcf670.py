"""HCF670 Milestone 2 Step 1: freeze accepted real-app HCF reviews into `dataset/real_apps/tvbench-hcf-v1/`.

Fails closed unless:
1. Target directory does not already exist (immutability guard).
2. `profile-restoration.json` verifies `restoredVerified == True` and valid 64-hex `profileEvidenceSHA256`.
3. Every case in `cases.json` has an accepted label with matching `imageSHA256`, non-empty `reviewer`,
   valid `box`, and valid `focus.box` whenever `focus.state == 'focused'`.
Maps review state `known_no_focus` -> protocol `verified_no_focus` in `manifest.json` while keeping
the original reviewed label JSON bytes intact under `labels/`.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil

import framework_projection604 as fp
import research_queue as q


DEFAULT_REVIEW_DIR = q.ROOT / 'reports/work/HCF670/review-pack-v1'
DEFAULT_RESTORATION_PATH = q.ROOT / 'reports/work/HCF670/capture-v1/profile-restoration.json'
DEFAULT_OUT_DIR = q.ROOT / 'dataset/real_apps/tvbench-hcf-v1'
SHA256_RE = re.compile(r'^[0-9a-fA-F]{64}$')

PROTOCOL_FOCUS_MAP = {
    'focused': 'focused',
    'known_no_focus': 'verified_no_focus',
    'verified_no_focus': 'verified_no_focus',
    'focused_cue_obscured': 'focused_cue_obscured',
    'unknown': 'unknown',
}


def _repo_or_abs_path(path: Path) -> str:
    resolved = path.resolve()
    root = q.ROOT.resolve()
    if resolved.is_relative_to(root):
        return resolved.relative_to(root).as_posix()
    return str(resolved)


def _valid_box(box, width, height):
    if not isinstance(box, list) or len(box) != 4:
        return False
    if not all(isinstance(v, (int, float)) for v in box):
        return False
    x, y, w, h = [float(v) for v in box]
    return x >= 0.0 and y >= 0.0 and w > 0.0 and h > 0.0 and x + w <= float(width) + 0.05 and y + h <= float(height) + 0.05


def freeze_tvbench_hcf(
    review_dir=DEFAULT_REVIEW_DIR,
    restoration_path=DEFAULT_RESTORATION_PATH,
    out_dir=DEFAULT_OUT_DIR,
):
    """Freeze accepted blinded reviews into an immutable `tvbench-hcf-v1` benchmark dataset."""
    review_dir = Path(review_dir)
    restoration_path = Path(restoration_path)
    out_dir = Path(out_dir)

    q.require(not out_dir.exists(), f'tvbench_hcf_exists:{out_dir}')
    cases_doc = q.load(review_dir / 'cases.json')
    restoration = q.load(restoration_path)
    q.require(restoration.get('restoredVerified') is True, f'profile_restoration_unverified:{restoration}')
    profile_sha = cases_doc.get('profileEvidenceSHA256') or restoration.get('profileEvidenceSHA256')
    q.require(isinstance(profile_sha, str) and bool(SHA256_RE.fullmatch(profile_sha)), f'invalid_profile_sha:{profile_sha}')
    q.require(cases_doc.get('focusStyle') == 'high_contrast', f'unexpected_focus_style:{cases_doc.get("focusStyle")}')

    cases = cases_doc.get('cases') or []
    q.require(len(cases) > 0, 'empty_review_cases')

    validated_rows = []
    reviewers = Counter()
    focus_counts = Counter()
    app_counts = Counter()

    for c in cases:
        cid = c['id']
        label_src = review_dir / 'labels' / f'{cid}.json'
        q.require(label_src.is_file(), f'missing_accepted_label:{cid}')
        label = q.load(label_src)
        rev = label.get('review') or {}
        q.require(rev.get('status') == 'accepted', f'label_not_accepted:{cid}:{rev.get("status")}')
        reviewer = str(rev.get('reviewer') or '').strip()
        q.require(bool(reviewer), f'missing_reviewer:{cid}')
        q.require(label.get('imageSHA256') == c.get('sha256'), f'label_sha_mismatch:{cid}')

        img_src = Path(c['image'])
        q.require(img_src.is_file(), f'missing_image:{cid}:{img_src}')
        actual_img_sha = hashlib.sha256(img_src.read_bytes()).hexdigest()
        q.require(actual_img_sha == c['sha256'], f'image_sha_mismatch:{cid}')

        meta_src = review_dir / 'metadata' / f'{cid}.json'
        q.require(meta_src.is_file(), f'missing_metadata:{cid}')
        meta = q.load(meta_src)
        q.require(meta.get('focusStyle') == 'high_contrast', f'metadata_focus_style:{cid}')
        q.require(meta.get('profileEvidenceSHA256') == profile_sha, f'metadata_profile_sha:{cid}')

        raw_focus = label.get('focus') or {}
        raw_state = raw_focus.get('state')
        q.require(raw_state in PROTOCOL_FOCUS_MAP, f'invalid_focus_state:{cid}:{raw_state}')
        proto_state = PROTOCOL_FOCUS_MAP[raw_state]

        width, height = int(c['width']), int(c['height'])
        target_box = raw_focus.get('box')
        if proto_state == 'focused':
            q.require(_valid_box(target_box, width, height), f'invalid_focus_box:{cid}:{target_box}')
            target_box = [float(v) for v in target_box]
        else:
            q.require(target_box is None, f'unexpected_focus_box_for_{proto_state}:{cid}')
            target_box = None

        reviewers[reviewer] += 1
        focus_counts[proto_state] += 1
        app_slug = c.get('appSlug') or c['app'].split('.')[-1]
        app_counts[app_slug] += 1

        validated_rows.append((c, img_src, label_src, meta_src, meta, proto_state, target_box, reviewer))

    # Materialize immutable benchmark directory
    (out_dir / 'images').mkdir(parents=True, exist_ok=False)
    (out_dir / 'labels').mkdir()
    (out_dir / 'metadata').mkdir()

    shutil.copy2(restoration_path, out_dir / 'profile-restoration.json')

    manifest_cases = []
    for c, img_src, label_src, meta_src, meta, proto_state, target_box, _ in validated_rows:
        cid = c['id']
        img_dst = out_dir / 'images' / f'{cid}.png'
        label_dst = out_dir / 'labels' / f'{cid}.json'
        meta_dst = out_dir / 'metadata' / f'{cid}.json'
        shutil.copy2(img_src, img_dst)
        shutil.copy2(label_src, label_dst)
        shutil.copy2(meta_src, meta_dst)

        app_slug = c.get('appSlug') or c['app'].split('.')[-1]
        layout_family = c.get('layoutFamily') or meta.get('layoutFamily') or c.get('flow') or cid
        capture_seq = c.get('captureSequence') or meta.get('captureSequence') or c.get('flow') or cid
        layout_id = f'{app_slug}:{layout_family}:{capture_seq}'

        manifest_cases.append({
            'id': cid,
            'app': c['app'],
            'appSlug': app_slug,
            'layoutId': layout_id,
            'layoutFamily': layout_family,
            'captureSequence': capture_seq,
            'screenID': c.get('screenID') or c.get('flow'),
            'status': 'captured',
            'width': int(c['width']),
            'height': int(c['height']),
            'focusStyle': 'high_contrast',
            'profileEvidenceSHA256': profile_sha,
            'focusState': proto_state,
            'targetBox': target_box,
            'beforeAfterPairIDs': meta.get('beforeAfterPairIDs') or [],
            'image': {
                'path': _repo_or_abs_path(img_dst),
                'sha256': c['sha256'],
            },
            'label': {
                'path': _repo_or_abs_path(label_dst),
                'sha256': hashlib.sha256(label_dst.read_bytes()).hexdigest(),
            },
            'metadata': {
                'path': _repo_or_abs_path(meta_dst),
                'sha256': hashlib.sha256(meta_dst.read_bytes()).hexdigest(),
            },
        })

    manifest = {
        'version': 'tvbench-hcf-v1',
        'protocol': 'tvbench-hcf-protocol-v1',
        'dataRole': 'benchmark-v1-reviewed',
        'focusStyle': 'high_contrast',
        'profileEvidenceSHA256': profile_sha,
        'restorationVerified': True,
        'frozenAtUTC': datetime.now(timezone.utc).isoformat(),
        'independentLayouts': len({r['layoutId'] for r in manifest_cases}),
        'totalCases': len(manifest_cases),
        'focusedScreens': focus_counts.get('focused', 0),
        'verifiedNoFocusScreens': focus_counts.get('verified_no_focus', 0),
        'unknownScreens': focus_counts.get('unknown', 0),
        'apps': dict(sorted(app_counts.items())),
        'reviewers': dict(sorted(reviewers.items())),
        'cases': manifest_cases,
    }
    q.save(out_dir / 'manifest.json', manifest)

    approval_record = {
        'version': 'user-evidence-approval-v1',
        'dataset': 'tvbench-hcf-v1',
        'protocol': 'tvbench-hcf-protocol-v1',
        'recordedAtUTC': datetime.now(timezone.utc).isoformat(),
        'reviewers': dict(sorted(reviewers.items())),
        'acceptedCases': len(manifest_cases),
        'scope': 'Reviewed real-app HCF benchmark labels only. Does not authorize detector training, threshold tuning on sealed-test, or model promotion.',
        'reviewPackSource': _repo_or_abs_path(review_dir),
    }
    q.save(out_dir / 'approval-record.json', approval_record)
    return manifest


def write_tvbench_manifest(dataset_dir=DEFAULT_OUT_DIR):
    """Write `tvbench-manifest.json` for `scripts/tvbench.py` without modifying frozen dataset files."""
    dataset_dir = Path(dataset_dir)
    frozen = q.load(dataset_dir / 'manifest.json')
    q.require(frozen.get('version') == 'tvbench-hcf-v1', f'unexpected_frozen_version:{frozen.get("version")}')
    tvbench_path = dataset_dir / 'tvbench-manifest.json'
    q.require(not tvbench_path.exists(), f'tvbench_manifest_exists:{tvbench_path}')

    apps_map = {}
    tv_cases = []
    seen_seq = set()
    for c in frozen['cases']:
        img_ref = dict(c['image'])
        lbl_ref = dict(c['label'])
        img_path = Path(img_ref['path']) if Path(img_ref['path']).is_absolute() else (q.ROOT / img_ref['path'])
        lbl_path = Path(lbl_ref['path']) if Path(lbl_ref['path']).is_absolute() else (q.ROOT / lbl_ref['path'])
        q.require(hashlib.sha256(img_path.read_bytes()).hexdigest() == img_ref['sha256'], f'img_sha:{c["id"]}')
        q.require(hashlib.sha256(lbl_path.read_bytes()).hexdigest() == lbl_ref['sha256'], f'lbl_sha:{c["id"]}')

        bundle = c['app']
        slug = c.get('appSlug') or bundle.split('.')[-1]
        apps_map[bundle] = {'id': bundle, 'slug': slug, 'name': slug, 'split': 'benchmark-hcf-v1'}

        seq = c.get('captureSequence') or c['layoutId']
        q.require(seq not in seen_seq, f'duplicate_capture_sequence:{seq}')
        seen_seq.add(seq)

        tv_cases.append({
            'id': c['id'],
            'app': bundle,
            'appSlug': slug,
            'flow': c.get('screenID') or c['id'],
            'status': 'captured',
            'width': int(c['width']),
            'height': int(c['height']),
            'layoutId': c['layoutId'],
            'captureSequence': seq,
            'focusStyle': c['focusStyle'],
            'profileEvidenceSHA256': c['profileEvidenceSHA256'],
            'image': img_ref,
            'labels': lbl_ref,
        })

    tv_manifest = {
        'version': 'tvbench-hcf-v1',
        'protocol': frozen.get('protocol', 'tvbench-hcf-protocol-v1'),
        'dataRole': frozen.get('dataRole', 'benchmark-v1-reviewed'),
        'focusStyle': frozen['focusStyle'],
        'profileEvidenceSHA256': frozen['profileEvidenceSHA256'],
        'classes': fp.tvos_classes(),
        'baseline': {'confidence': 0.25},
        'apps': [apps_map[k] for k in sorted(apps_map)],
        'independentLayouts': len({c['layoutId'] for c in tv_cases}),
        'uniqueCaptureSequences': len(seen_seq),
        'cases': tv_cases,
    }
    q.save(tvbench_path, tv_manifest)
    return tv_manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--review-dir', type=Path, default=DEFAULT_REVIEW_DIR)
    parser.add_argument('--restoration', type=Path, default=DEFAULT_RESTORATION_PATH)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument('--write-tvbench-manifest', action='store_true',
                        help='Create tvbench-manifest.json inside an already-frozen tvbench-hcf-v1 folder.')
    args = parser.parse_args()
    if args.write_tvbench_manifest:
        tv = write_tvbench_manifest(dataset_dir=args.out)
        print(json.dumps({
            'version': tv['version'],
            'cases': len(tv['cases']),
            'independentLayouts': tv['independentLayouts'],
            'uniqueCaptureSequences': tv['uniqueCaptureSequences'],
            'apps': [a['slug'] for a in tv['apps']],
        }, indent=2))
        return
    manifest = freeze_tvbench_hcf(
        review_dir=args.review_dir,
        restoration_path=args.restoration,
        out_dir=args.out,
    )
    print(json.dumps({
        'version': manifest['version'],
        'totalCases': manifest['totalCases'],
        'independentLayouts': manifest['independentLayouts'],
        'focusedScreens': manifest['focusedScreens'],
        'verifiedNoFocusScreens': manifest['verifiedNoFocusScreens'],
        'apps': manifest['apps'],
    }, indent=2))


if __name__ == '__main__':
    main()
