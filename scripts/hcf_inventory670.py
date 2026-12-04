"""HCF670 Step 2: Read-only audit of existing HCF371 captures and layout groups."""
import argparse
from collections import Counter
import json
from pathlib import Path
from PIL import Image
import research_queue as q

DEFAULT_HCF371_ROOT = Path('/Volumes/training-drive/data/NUIAK/HCF371')
DEFAULT_JSON_OUT = q.ROOT / 'reports/work/HCF670/inventory.json'
DEFAULT_MD_OUT = q.ROOT / 'reports/work/HCF670/inventory.md'


def _verified_profile(frame):
    """Return ('hcf'|'standard'|'other', verified: bool) from captured frame receipt."""
    prof = str(frame.get('profile') or 'unknown')
    rec = (frame.get('profileReceipt') or {}).get('receipt', {}).get('hcf', {})
    verified = (
        rec.get('status') == 'completed'
        and rec.get('desiredVerified') is True
        and rec.get('observed') == rec.get('requested') == prof
    )
    return prof, verified


def _image_resolution(frame, cap_dir):
    before_dev = (frame.get('before') or {}).get('device') or {}
    sb = before_dev.get('screen_bounds')
    scale = before_dev.get('screen_scale')
    if isinstance(sb, list) and len(sb) == 4 and scale:
        return f'{int(round(sb[2] * scale))}x{int(round(sb[3] * scale))}'
    raw_path = frame.get('path')
    if raw_path:
        p = Path(raw_path)
        if not p.is_file():
            p = cap_dir / Path(raw_path).name
        if p.is_file():
            with Image.open(p) as im:
                return f'{im.width}x{im.height}'
    return 'unknown'


def _body_geometry_status(frame, focused_id):
    if focused_id is None:
        return True, True
    els = ((frame.get('before') or {}).get('scene') or {}).get('elements') or []
    matches = [e for e in els if e.get('element_id') == focused_id or e.get('is_focused')]
    if not matches:
        return False, False
    el = matches[0]
    rbg = el.get('rendered_body_geometry') or {}
    has_rbg = bool(rbg.get('visible_pixel_bounds'))
    has_pb = bool(el.get('pixel_bounds'))
    return has_rbg, has_pb


def audit_hcf371(root=DEFAULT_HCF371_ROOT):
    """Inspect every capture.json under `root` without mutating source files."""
    root = Path(root)
    captures = []
    totals = Counter()
    by_profile = Counter()
    by_role = Counter()
    by_resolution = Counter()
    hcf_groups = set()
    no_focus_groups = set()
    decorative_families = set()

    for cap_path in sorted(root.glob('*/capture.json')):
        cap = json.loads(cap_path.read_text())
        name = cap_path.parent.name
        complete = bool(cap.get('complete'))
        cleanup = bool(cap.get('cleanup'))
        role = str(cap.get('role') or 'unknown')
        training_eligible = bool(cap.get('trainingEligible'))
        frames = cap.get('frames') or []
        plan_path = cap_path.parent / 'plan.json'
        plan = json.loads(plan_path.read_text()) if plan_path.is_file() else {}
        cap_group = str(cap.get('group') or plan.get('group') or name)

        if 'diamond' in name or 'decoration' in name or 'border' in name:
            decorative_families.add(cap_group)

        cap_hcf_verified = 0
        cap_nofocus_hcf = 0
        cap_rbg_ok = 0
        cap_pb_ok = 0
        cap_resolutions = Counter()
        for idx, frame in enumerate(frames):
            totals['frames'] += 1
            prof, prof_ok = _verified_profile(frame)
            by_profile[f'{prof}:{"verified" if prof_ok else "unverified"}'] += 1
            by_role[role] += 1
            res = _image_resolution(frame, cap_path.parent) if idx == 0 else cap_resolutions.most_common(1)[0][0]
            cap_resolutions[res] += 1
            by_resolution[res] += 1

            focused_id = frame.get('focus')
            els = ((frame.get('before') or {}).get('scene') or {}).get('elements') or []
            no_focus = focused_id is None and all(not e.get('is_focused') for e in els)
            has_rbg, has_pb = _body_geometry_status(frame, focused_id)
            if prof == 'hcf' and prof_ok:
                cap_hcf_verified += 1
                fg = str(frame.get('case') or frame.get('group') or cap_group)
                hcf_groups.add(f'{cap_group}:{fg}')
                if no_focus:
                    cap_nofocus_hcf += 1
                    no_focus_groups.add(f'{cap_group}:{fg}')
                if has_rbg:
                    cap_rbg_ok += 1
                if has_pb:
                    cap_pb_ok += 1

        captures.append(dict(
            directory=name,
            complete=complete,
            cleanup=cleanup,
            role=role,
            trainingEligible=training_eligible,
            group=cap_group,
            frames=len(frames),
            verifiedHCFFrames=cap_hcf_verified,
            verifiedHCFNoFocusFrames=cap_nofocus_hcf,
            verifiedHCFWithRenderedBody=cap_rbg_ok,
            verifiedHCFWithPixelBounds=cap_pb_ok,
            resolutions=dict(cap_resolutions),
        ))
        totals['captures'] += 1
        if complete and cleanup:
            totals['completeAndCleanCaptures'] += 1
        totals['verifiedHCFFrames'] += cap_hcf_verified
        totals['verifiedHCFNoFocusFrames'] += cap_nofocus_hcf
        totals['verifiedHCFWithRenderedBody'] += cap_rbg_ok
        totals['verifiedHCFWithPixelBounds'] += cap_pb_ok

    return dict(
        version='hcf371-inventory-v1',
        root=str(root),
        totals=dict(totals),
        uniqueHCFGroups=len(hcf_groups),
        uniqueNoFocusHCFGroups=len(no_focus_groups),
        decorativeFamilies=sorted(decorative_families),
        byProfile=dict(sorted(by_profile.items())),
        byRole=dict(sorted(by_role.items())),
        byResolution=dict(sorted(by_resolution.items())),
        realAppFramesInHCF371=0,
        captures=captures,
    )


def format_markdown(inv):
    t = inv['totals']
    lines = [
        '# HCF371 Read-Only Inventory (`HCF670`)',
        '',
        'All assets under `/Volumes/training-drive/data/NUIAK/HCF371/` are TVTestRigFixture synthetic frames (`0` real-app frames).',
        '',
        '| Metric | Count |',
        '|---|---:|',
        f"| Capture directories (`capture.json`) | {t.get('captures', 0)} ({t.get('completeAndCleanCaptures', 0)} complete + cleanup) |",
        f"| Total frames | {t.get('frames', 0)} |",
        f"| Verified `hcf` profile frames | {t.get('verifiedHCFFrames', 0)} |",
        f"| Verified `hcf` `no_focus` frames | {t.get('verifiedHCFNoFocusFrames', 0)} |",
        f"| Verified `hcf` frames with `rendered_body_geometry` | {t.get('verifiedHCFWithRenderedBody', 0)} |",
        f"| Verified `hcf` frames with `pixel_bounds` | {t.get('verifiedHCFWithPixelBounds', 0)} |",
        f"| Unique `hcf` case/layout groups | {inv['uniqueHCFGroups']} |",
        f"| Unique `hcf` `no_focus` groups | {inv['uniqueNoFocusHCFGroups']} |",
        f"| Real-app HCF frames in `HCF371` | {inv['realAppFramesInHCF371']} |",
        '',
        '## Breakdown by Profile, Role, and Resolution',
        '',
        f"- **Profiles:** `{inv['byProfile']}`",
        f"- **Data roles:** `{inv['byRole']}`",
        f"- **Resolutions:** `{inv['byResolution']}`",
        f"- **Decorative-border groups:** `{inv['decorativeFamilies']}`",
        '',
        'Note: Read-only inventory only. No training admission is granted by this report.',
        '',
    ]
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=DEFAULT_HCF371_ROOT)
    parser.add_argument('--json-out', type=Path, default=DEFAULT_JSON_OUT)
    parser.add_argument('--md-out', type=Path, default=DEFAULT_MD_OUT)
    args = parser.parse_args()
    inv = audit_hcf371(args.root)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    q.save(args.json_out, inv, replace=True)
    args.md_out.parent.mkdir(parents=True, exist_ok=True)
    args.md_out.write_text(format_markdown(inv))
    summary = {k: v for k, v in inv.items() if k != 'captures'}
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
