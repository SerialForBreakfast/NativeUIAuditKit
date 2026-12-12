"""Draw small HCF-style tvOS fixture screens with annotation schema v1.3 sidecars and a profile declaration.

Fixtures exercise the template pipeline end to end. They are not training data and establish no accuracy.
Each layout is a grid of controls on a dark background. A focused control gets the HCF cue: a white outer ring
separated from the control body by a dark moat. Some layouts have no focused control, some two (an `unknown`
frame) and some an occluded focused control (`focused_cue_obscured`).

Usage: hcf_fixture_frames.py OUT_DIR [--layouts 40] [--seed 7]
"""
import argparse
import hashlib
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw

WIDTH, HEIGHT = 960, 540
BACKGROUND, BODY, BODY_TEXT, RING, MOAT = (18, 20, 26), (74, 78, 90), (150, 154, 166), (250, 250, 250), (8, 8, 10)
IMAGE_DEFAULTS = dict(scale=1, platform='tvOS', osVersion='26.0', deviceName='fixture', interfaceIdiom='tv',
                      orientation='landscape', colorScheme='dark', dynamicTypeSize='large', locale='en_US',
                      layoutDirection='ltr', safeAreaInsets=dict(top=0.0, left=0.0, bottom=0.0, right=0.0),
                      reduceTransparency=False, increaseContrast=True, boldText=False, buttonShapes=False,
                      onOffLabels=False, smartInvert=False)
SIMULATOR_STATE = dict(time='09:41', batteryLevel=100, batteryState='charging', cellularBars=0, wifiBars=3, operatorName='')


def _grid(rng):
    columns, rows = rng.choice([(3, 2), (4, 2), (4, 3), (5, 2)])
    margin_x, margin_y = rng.randint(50, 110), rng.randint(60, 120)
    gap = rng.randint(30, 48)
    cell_w = (WIDTH - 2 * margin_x - (columns - 1) * gap) // columns
    cell_h = min((HEIGHT - 2 * margin_y - (rows - 1) * gap) // rows, int(cell_w * 0.62))
    return [[margin_x + c * (cell_w + gap), margin_y + r * (cell_h + gap), cell_w, cell_h]
            for r in range(rows) for c in range(columns)]


def _draw_control(draw, box, focused):
    x, y, w, h = box
    if focused:
        draw.rectangle([x - 7, y - 7, x + w + 6, y + h + 6], fill=RING)
        draw.rectangle([x - 3, y - 3, x + w + 2, y + h + 2], fill=MOAT)
    draw.rectangle([x, y, x + w - 1, y + h - 1], fill=BODY)
    draw.rectangle([x + w // 6, y + h // 2 - 3, x + w - w // 6, y + h // 2 + 3], fill=BODY_TEXT)


def _element(index, box, focused, occluded):
    """One annotation 1.3 element that passes the full Draft 7 schema."""
    x, y, w, h = box
    return dict(id=f'control-{index}', elementType='collectionItem', framework='tvOS-UIKit',
                boundsPixels=dict(x=x, y=y, width=w, height=h), boundsPoints=dict(x=float(x), y=float(y), width=float(w), height=float(h)),
                boundsVisionNormalized=dict(x=round(x / WIDTH, 6), y=round(1 - (y + h) / HEIGHT, 6), width=round(w / WIDTH, 6),
                                            height=round(h / HEIGHT, 6)),
                visibleText=None, accessibilityLabel=f'Control {index}', accessibilityHint=None, traits=['button'],
                state=dict(isEnabled=True, isSelected=False, isFocused=focused), occluded=occluded,
                occlusionType='splitView' if occluded else None, excluded=False, exclusionReason=None, knownIssues=[])


def draw_layout(out_dir, family, seed, kind, focus_style='high_contrast'):
    """kind: focused | no_focus | two_focused | occluded. Writes <stem>.png and <stem>.json; returns the sidecar path."""
    rng = random.Random(f'{family}/{seed}')
    boxes = _grid(rng)
    focus = {'focused': [rng.randrange(len(boxes))], 'occluded': [rng.randrange(len(boxes))], 'no_focus': [],
             'two_focused': rng.sample(range(len(boxes)), 2)}[kind]
    image = Image.new('RGB', (WIDTH, HEIGHT), BACKGROUND)
    draw = ImageDraw.Draw(image)
    for index, box in enumerate(boxes):
        _draw_control(draw, box, index in focus)
    if kind == 'occluded':
        x, y, w, h = boxes[focus[0]]
        draw.rectangle([x - 20, y - 20, x + w + 20, y + h + 20], fill=(40, 40, 46))
    stem = f'{family}-{seed}'
    path = Path(out_dir) / f'{stem}.png'
    image.save(path)
    elements = [_element(i, b, i in focus, kind == 'occluded' and i in focus) for i, b in enumerate(boxes)]
    sidecar = dict(schemaVersion='1.3', taxonomyVersion='1.1', imageSHA256=hashlib.sha256(path.read_bytes()).hexdigest(),
                   image=dict(IMAGE_DEFAULTS, fileName=path.name, pixelWidth=WIDTH, pixelHeight=HEIGHT,
                              increaseContrast=focus_style == 'high_contrast'),
                   generatorProfile=dict(templateFamily=family, seed=seed, generatorVersion='hcf-fixture-v1',
                                         isolationTemplate=False, lowDensity=False, simulatorState=SIMULATOR_STATE),
                   elements=elements)
    sidecar_path = Path(out_dir) / f'{stem}.json'
    sidecar_path.write_text(json.dumps(sidecar, indent=2) + '\n')
    return sidecar_path


def write_declaration(path, focus_style='high_contrast'):
    doc = dict(version='hcf-profile-declaration-v1', focusStyle=focus_style, noFocusMeansVerified=True, authored=True, app='hcf-fixture',
               evidence='Synthetic fixture drawn with the HCF ring cue by hcf_fixture_frames.py; no OS settings evidence.')
    Path(path).write_text(json.dumps(doc, indent=2) + '\n')
    return Path(path)


def generate(out_dir, layouts=40, seed=7, focus_style='high_contrast'):
    """Return (sidecar paths, declaration path). Kinds rotate so every role sees focused and no-focus layouts."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    kinds = ['focused', 'focused', 'no_focus', 'focused', 'no_focus', 'focused', 'two_focused', 'occluded']
    sidecars = [draw_layout(out_dir, f'fixture-{index:03d}', seed, kinds[index % len(kinds)], focus_style) for index in range(layouts)]
    return sidecars, write_declaration(out_dir / 'declaration.json', focus_style)


def frames(out_dir, layouts=40, seed=7):
    """Generate fixtures and write `frames.json` (hcf-frames-v1) beside them. Returns (path, document)."""
    import hcf_frames
    import research_queue as q
    sidecars, declaration = generate(out_dir, layouts, seed)
    doc = hcf_frames.build(sidecars, declaration)
    path = Path(out_dir) / 'frames.json'
    q.save(path, doc, replace=True)
    return path, doc


def detections(frames, detector, focused_score=0.8, control_score=0.9):
    """A stand-in `hcf-detections-v1` run: every annotated control, plus a `focused` box per focused control."""
    rows = []
    for f in frames:
        dets = [dict(cls='collectionItem', box=c['box'], score=control_score) for c in f['controls']]
        dets += [dict(cls='focused', box=c['box'], score=focused_score) for c in f['controls'] if c['focused']]
        rows.append(dict(id=f['id'], detections=dets))
    return dict(version='hcf-detections-v1', detector=detector, classNames=None, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('out', type=Path)
    parser.add_argument('--layouts', type=int, default=40)
    parser.add_argument('--seed', type=int, default=7)
    args = parser.parse_args()
    sidecars, declaration = generate(args.out, args.layouts, args.seed)
    print(json.dumps(dict(sidecars=len(sidecars), declaration=str(declaration)), indent=2))


if __name__ == '__main__':
    main()
