"""TRAIN666 H2 D2p: D2 plus `picture` boxes for Fixture artwork (label correction, 2026-11-26).

Joe in chat, 2026-11-26: "Ok i go with your recommendation" (replace queued H2 arm C with the D2p label correction).
Audit: reports/work/TRAIN666/data-gold-standard/README.md. D2 Fixture rows label each card as `cell` and never label its
artwork, although every Fixture sidecar records `artwork_geometry`. The benchmark labels that artwork as `picture`.

Rule (no other change to D2: same rows, images, groups, roles and existing boxes):
- Fixture rows only (generator, programme and real rows are unchanged).
- Scene: `focused_scene` for a `_focused.png` image, else `baseline_scene`.
- Only elements that already have a box in the row get a picture box, so excluded or partial cards stay excluded.
- Unfocused element: the artwork box is `artwork_geometry.pixel_bounds` ([x, y, w, h], image pixels).
- Focused element: the focus effect scales the drawn body. If the focused scene already reports artwork bounds that differ
  from the unfocused ones, the Fixture measured the drawn artwork: use them as is (414 of 1,280 focused cards in D2, for
  example heroes). Otherwise map the artwork box with the scale and offset from the measured unfocused body (baseline
  scene) to the measured focused body (presentation layer). Without both measurements, add no box.
- Clip to the image. Drop a box if clipping removes more than half of it, or if an unfocused artwork box is not inside the
  element's existing box (2 px tolerance).
Usage: d2p_membership666.py --out reports/work/TRAIN666/membership/d2p-v1
"""
import argparse
import copy
import json
from collections import Counter
from pathlib import Path

import research_queue as q
import ttr_detector_ingest604 as ingest
from template_inputs398 import pin

D2 = q.ROOT / 'reports/work/TRAIN666/membership/d2-v1/membership.json'
FORBIDDEN = (q.ROOT / 'reports/work/TRAIN666/h1-scoring-31layouts/manifest-31layouts.json',
             q.ROOT / 'dataset/real_apps/tvbench-v1/sealed-manifest-v2.json')
FIXTURE_SKIP = ('px-', 'realapp', 'programme')
TOLERANCE = 2.0


def sidecar(image_path):
    p = str(image_path)
    for suffix in ('_focused.png', '_unfocused.png'):
        if p.endswith(suffix):
            return Path(p[: -len(suffix)] + '_metadata.json')
    return None


def clip(box, width, height):
    x, y, w, h = box
    x0, y0, x1, y1 = max(0.0, x), max(0.0, y), min(float(width), x + w), min(float(height), y + h)
    if x1 <= x0 or y1 <= y0:
        return None, 0.0
    return [x0, y0, x1 - x0, y1 - y0], (x1 - x0) * (y1 - y0) / (w * h)


def inside(inner, outer, tol=TOLERANCE):
    return (inner[0] >= outer[0] - tol and inner[1] >= outer[1] - tol and
            inner[0] + inner[2] <= outer[0] + outer[2] + tol and inner[1] + inner[3] <= outer[1] + outer[3] + tol)


def measured_body(element):
    body = element.get('rendered_body_geometry') or {}
    if body.get('availability') == 'measured' and body.get('source') == 'native_body_presentation_layer':
        return body.get('full_pixel_bounds')
    return None


def pictures_for_row(row, meta):
    """Return (picture controls, Counter of outcomes) for 1 Fixture row and its sidecar."""
    focused_image = row['image']['path'].endswith('_focused.png')
    scene = meta.get('focused_scene' if focused_image else 'baseline_scene') or {}
    baseline = {e['element_id']: e for e in (meta.get('baseline_scene') or {}).get('elements', [])}
    focus_id = scene.get('focused_element_id') if focused_image else None
    boxes = {c['id'].split('_', 1)[1]: c['bounds'] for c in row['controls'] if '_' in c['id']}
    out, stats = [], Counter()
    for element in scene.get('elements', []):
        art = (element.get('artwork_geometry') or {}).get('pixel_bounds')
        eid = element.get('element_id')
        if not art:
            continue
        if eid not in boxes:
            stats['element_not_in_row'] += 1; continue
        art = [float(v) for v in art]
        base_art = ((baseline.get(eid) or {}).get('artwork_geometry') or {}).get('pixel_bounds')
        if (eid == focus_id or element.get('is_focused')) and base_art and [round(float(v), 1) for v in base_art] != [round(v, 1) for v in art]:
            stats['focused_already_presentation'] += 1  # The Fixture already reports the drawn (scaled) artwork; use it as is.
        elif eid == focus_id or element.get('is_focused'):
            b0 = measured_body(baseline.get(eid, {})); b1 = measured_body(element)
            if not (b0 and b1 and b0[2] > 0 and b0[3] > 0):
                stats['focused_body_unmeasured'] += 1; continue
            sx, sy = b1[2] / b0[2], b1[3] / b0[3]
            art = [b1[0] + (art[0] - b0[0]) * sx, b1[1] + (art[1] - b0[1]) * sy, art[2] * sx, art[3] * sy]
            stats['focused_scaled'] += 1
        elif not inside(art, boxes[eid]):
            stats['artwork_outside_element'] += 1; continue
        box, kept = clip(art, row['width'], row['height'])
        if box is None or kept < 0.5:
            stats['clipped'] += 1; continue
        out.append({'id': f'p_{eid}', 'bounds': [round(v, 3) for v in box], 'class': 'picture'})
        stats['added'] += 1
    return out, stats


def build(out, source=D2):
    out = Path(out); path = out / 'membership.json'
    q.require(not path.exists(), f'd2p_membership666_immutable_target_exists:{path}')
    base = q.load(source); q.require(base.get('membershipVersion') == 'train666-d2-v1', 'd2p_membership666_source_not_d2')
    q.require('picture' in base['names'], 'd2p_membership666_no_picture_class')
    rows, stats, rows_changed = [], Counter(), Counter()
    for row in base['rows']:
        row = copy.deepcopy(row)
        meta_path = sidecar(row['image']['path'])
        meta_path = q.ROOT / meta_path if meta_path and not meta_path.is_absolute() else meta_path
        if not row['group'].startswith(FIXTURE_SKIP):
            q.require(meta_path is not None and meta_path.is_file(), 'd2p_membership666_fixture_sidecar_missing:' + row['id']) if meta_path else stats.update(['fixture_row_without_sidecar_name'])
        if not row['group'].startswith(FIXTURE_SKIP) and meta_path and meta_path.is_file():
            q.require(not any(c['class'] == 'picture' for c in row['controls']), 'd2p_membership666_fixture_row_has_picture:' + row['id'])
            pictures, s = pictures_for_row(row, q.load(meta_path))
            stats.update(s); row['controls'] = row['controls'] + pictures
            rows_changed[row['role']] += bool(pictures)
        rows.append(row)
    q.require([r['id'] for r in rows] == [r['id'] for r in base['rows']], 'd2p_membership666_rows_changed')
    doc = dict(base, rows=rows, membershipVersion='train666-d2p-v1', mode='d2p',
               targetScope='TRAIN666 H2 D2p: D2 with Fixture artwork labelled as picture (label correction; rows unchanged).',
               limitation=base.get('limitation', '') + ' D2p adds picture boxes from Fixture artwork_geometry; focused artwork uses the measured presentation-layer scale.',
               source=dict(d2=pin(source), rule='scripts/d2p_membership666.py'))
    audit = ingest.audit_membership(doc, tvbench_paths=FORBIDDEN)
    out.mkdir(parents=True, exist_ok=True); q.save(path, doc)
    audit.update(membership=pin(path), source=pin(source), pictureRule=dict(stats), rowsWithAddedPictures=dict(rows_changed),
                 classCounts=dict(Counter(c['class'] for r in rows for c in r['controls'])))
    q.save(out / 'audit.json', audit)
    return audit


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(build(args.out), indent=1))
