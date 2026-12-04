"""HCF670 Step 3: Resolution-normalized deterministic HCF outer-ring & filled-row proposer.

Strictly gated on verified OS profile (`focus_style == 'high_contrast'` and 64-hex `profile_evidence_sha256`).
Fixes TTR HCFOuterRingDetector defects:
1. Proportional ring-to-body inset by image height (supports both 1080p and 4K identically).
2. 3-of-4 visible side support for controls clipped at screen edges.
3. Unified emission of `ring` (white outer ring + dark inner moat) and `filled_row` (bright pill) proposals.
"""
import argparse
from collections import deque
import json
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image

VERSION = 'hcf-proposer-670-v1'
SHA256_RE = re.compile(r'^[0-9a-fA-F]{64}$')


def _verified_profile(focus_style, profile_evidence_sha256):
    return (
        focus_style == 'high_contrast'
        and isinstance(profile_evidence_sha256, str)
        and bool(SHA256_RE.fullmatch(profile_evidence_sha256))
    )


def _clip_box(box, w, h):
    x1 = max(0.0, float(box[0]))
    y1 = max(0.0, float(box[1]))
    x2 = min(float(w), float(box[0]) + float(box[2]))
    y2 = min(float(h), float(box[1]) + float(box[3]))
    return [round(x1, 2), round(y1, 2), round(max(0.0, x2 - x1), 2), round(max(0.0, y2 - y1), 2)]


def _analyze_ring_sides(luma, sat, left, top, right, bottom, band):
    h, w = luma.shape
    sides = []
    moats = []
    outers = []
    strokes = []

    for horizontal, leading in ((True, True), (True, False), (False, True), (False, False)):
        lo = left if horizontal else top
        hi = right if horizontal else bottom
        edge = (top if leading else bottom) if horizontal else (left if leading else right)
        direction = 1 if leading else -1
        clipped_side = (edge <= 1) or (edge >= (h - 2 if horizontal else w - 2))
        if clipped_side:
            sides.append((0.0, 0.0, True))
            continue

        span = hi - lo + 1
        inset = max(1, span // 5)
        start = lo + inset
        end = hi - inset
        if end < start:
            sides.append((0.0, 0.0, False))
            continue

        supported = 0
        count = 0
        moat_sum = 0.0
        outer_sum = 0.0
        widths = []
        for along in range(start, end + 1):
            peak = 0.0
            bright_px = 0
            min_sat = 1.0
            for o in range(band):
                pos = edge + direction * o
                if pos < 0 or pos >= (h if horizontal else w):
                    continue
                val = float(luma[pos, along] if horizontal else luma[along, pos])
                sval = float(sat[pos, along] if horizontal else sat[along, pos])
                if val > peak:
                    peak = val
                    min_sat = sval
                elif val == peak:
                    min_sat = min(min_sat, sval)
                if val >= 160.0 / 255.0:
                    bright_px += 1

            # Inner moat check past the white stroke
            inner_min = 1.0
            for o in range(1, band + 3):
                p1 = edge + direction * o
                p2 = edge + direction * (o + 1)
                lim = h if horizontal else w
                if 0 <= p1 < lim and 0 <= p2 < lim:
                    v1 = float(luma[p1, along] if horizontal else luma[along, p1])
                    v2 = float(luma[p2, along] if horizontal else luma[along, p2])
                    inner_min = min(inner_min, max(v1, v2))

            # Outer contrast check immediately outside the ring
            out_pos = edge - direction * max(2, band)
            if 0 <= out_pos < (h if horizontal else w):
                outer_val = float(luma[out_pos, along] if horizontal else luma[along, out_pos])
            else:
                outer_val = peak

            moat_d = peak - inner_min
            outer_d = peak - outer_val
            if peak >= 160.0 / 255.0 and min_sat <= 0.25 and min(moat_d, outer_d) >= 0.12:
                supported += 1
                widths.append(bright_px)
            moat_sum += moat_d
            outer_sum += outer_d
            count += 1

        sup_frac = supported / max(1, count)
        moats.append(moat_sum / max(1, count))
        outers.append(outer_sum / max(1, count))
        if widths:
            strokes.append(float(np.mean(widths)))
        sides.append((sup_frac, moat_sum / max(1, count), False))

    unclipped = [s for s in sides if not s[2]]
    if len(unclipped) < 3:
        return None
    sup_vals = sorted(s[0] for s in sides)
    min_all = sup_vals[0]
    min_3of4 = sup_vals[1]  # ignores at most 1 clipped/occluded side
    has_clipped = any(s[2] for s in sides)
    required_sup = min_3of4 if has_clipped else min_all
    if required_sup < 0.60 or (min(moats) if moats else 0.0) < 0.10:
        return None

    stroke_consistency = 1.0
    if len(strokes) >= 2 and np.mean(strokes) > 0:
        stroke_consistency = max(0.0, 1.0 - float(np.std(strokes) / np.mean(strokes)))

    return dict(
        clipped=has_clipped,
        side_support_min=round(float(min_all), 4),
        side_support_3of4=round(float(min_3of4), 4),
        moat_contrast_min=round(float(min(moats) if moats else 0.0), 4),
        outer_contrast_min=round(float(min(outers) if outers else 0.0), 4),
        stroke_consistency=round(stroke_consistency, 4),
    )


def analyze_image(image, focus_style, profile_evidence_sha256, long_edge=1280, ring_inset_ratio=0.0135):
    """Run resolution-normalized deterministic ring + filled-row proposals on one verified HCF image."""
    t0 = time.monotonic()
    if not _verified_profile(focus_style, profile_evidence_sha256):
        return dict(
            version=VERSION,
            state='profile_unverified',
            navigationEligible=False,
            candidates=[],
            analysisMilliseconds=round((time.monotonic() - t0) * 1000.0, 3),
        )

    if isinstance(image, (str, Path)):
        with Image.open(image) as im:
            rgb = np.asarray(im.convert('RGB'), dtype=np.uint8)
    elif isinstance(image, Image.Image):
        rgb = np.asarray(image.convert('RGB'), dtype=np.uint8)
    else:
        rgb = np.asarray(image, dtype=np.uint8)

    orig_h, orig_w = rgb.shape[:2]
    scale = min(1.0, float(long_edge) / float(max(orig_w, orig_h)))
    w = max(1, int(round(orig_w * scale)))
    h = max(1, int(round(orig_h * scale)))
    if w != orig_w or h != orig_h:
        resized = np.asarray(Image.fromarray(rgb).resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    else:
        resized = rgb.astype(np.float32) / 255.0

    luma = 0.299 * resized[:, :, 0] + 0.587 * resized[:, :, 1] + 0.114 * resized[:, :, 2]
    cmax = resized.max(axis=2)
    cmin = resized.min(axis=2)
    sat = np.where(cmax > 1e-4, (cmax - cmin) / np.maximum(cmax, 1e-4), 0.0)
    mask = (luma >= 160.0 / 255.0) & (sat <= 0.30)

    seen = np.zeros((h, w), dtype=bool)
    candidates = []
    ring_inset_orig = ring_inset_ratio * float(orig_h)

    ys, xs = np.nonzero(mask)
    for sy, sx in zip(ys.tolist(), xs.tolist()):
        if seen[sy, sx]:
            continue
        q = deque([(sy, sx)])
        seen[sy, sx] = True
        left = right = sx
        top = bottom = sy
        count = 0
        while q:
            cy, cx = q.popleft()
            count += 1
            if cx < left: left = cx
            if cx > right: right = cx
            if cy < top: top = cy
            if cy > bottom: bottom = cy
            y0, y1 = max(0, cy - 1), min(h - 1, cy + 1)
            x0, x1 = max(0, cx - 1), min(w - 1, cx + 1)
            for ny in range(y0, y1 + 1):
                for nx in range(x0, x1 + 1):
                    if not seen[ny, nx] and mask[ny, nx]:
                        seen[ny, nx] = True
                        q.append((ny, nx))

        bw = right - left + 1
        bh = bottom - top + 1
        if bw < 20 or bh < 14:
            continue
        frac = float(bw * bh) / float(w * h)
        fill = float(count) / float(bw * bh)
        if frac < 0.0015 or frac > 0.50:
            continue

        aspect = float(bw) / float(bh)
        band = max(3, min(14, min(bw, bh) // 8))
        orig_box = [
            float(left) * orig_w / float(w),
            float(top) * orig_h / float(h),
            float(bw) * orig_w / float(w),
            float(bh) * orig_h / float(h),
        ]

        # 1. Filled white pill (TVSettings row / .plain button)
        if fill >= 0.65 and 2.5 <= aspect <= 20.0 and frac <= 0.22:
            inside_luma = float(luma[top:bottom + 1, left:right + 1].mean())
            ext = []
            if top - band >= 0:
                ext.append(float(luma[top - band, left:right + 1].mean()))
            if bottom + band < h:
                ext.append(float(luma[bottom + band, left:right + 1].mean()))
            if left - band >= 0:
                ext.append(float(luma[top:bottom + 1, left - band].mean()))
            if right + band < w:
                ext.append(float(luma[top:bottom + 1, right + band].mean()))
            filled_contrast = inside_luma - (max(ext) if ext else 1.0)
            if inside_luma >= 0.60 and len(ext) >= 3 and filled_contrast >= 0.25:
                clipped = len(ext) < 4
                candidates.append(dict(
                    bounds=_clip_box(orig_box, orig_w, orig_h),
                    proposal_kind='filled_row',
                    clipped=clipped,
                    side_support_min=round(fill, 4),
                    side_support_3of4=round(fill, 4),
                    moat_contrast_min=0.0,
                    outer_contrast_min=round(filled_contrast, 4),
                    stroke_consistency=1.0,
                    filled_contrast=round(filled_contrast, 4),
                ))
            continue

        # 2. Hollow high-contrast outer ring + dark moat
        if 0.02 <= fill <= 0.58 and aspect < 20.0:
            diag = _analyze_ring_sides(luma, sat, left, top, right, bottom, band)
            if diag is None:
                continue
            # Proportionally contract outer ring inward to control body frame;
            # skip inset on clipped edge touching viewport boundary.
            bx1 = orig_box[0] + (0.0 if left <= 1 else ring_inset_orig)
            by1 = orig_box[1] + (0.0 if top <= 1 else ring_inset_orig)
            bx2 = orig_box[0] + orig_box[2] - (0.0 if right >= w - 2 else ring_inset_orig)
            by2 = orig_box[1] + orig_box[3] - (0.0 if bottom >= h - 2 else ring_inset_orig)
            if bx2 - bx1 >= 12.0 and by2 - by1 >= 12.0:
                body_box = _clip_box([bx1, by1, bx2 - bx1, by2 - by1], orig_w, orig_h)
                candidates.append(dict(
                    bounds=body_box,
                    ring_bounds=_clip_box(orig_box, orig_w, orig_h),
                    proposal_kind='ring',
                    filled_contrast=0.0,
                    **diag,
                ))

        if len(candidates) >= 64:
            break

    return dict(
        version=VERSION,
        state='candidate' if len(candidates) == 1 else ('multiple' if candidates else 'no_candidate'),
        navigationEligible=False,
        imageSize=[orig_w, orig_h],
        analysisSize=[w, h],
        candidates=candidates,
        analysisMilliseconds=round((time.monotonic() - t0) * 1000.0, 3),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--focus-style', default='high_contrast')
    parser.add_argument('--profile-sha256', required=True)
    args = parser.parse_args()
    print(json.dumps(analyze_image(args.image, args.focus_style, args.profile_sha256), indent=2))


if __name__ == '__main__':
    main()
