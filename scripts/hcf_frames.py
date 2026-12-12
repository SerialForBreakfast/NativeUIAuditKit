"""HCF frame records (`hcf-frames-v1`) for the Focus and HCF experiment templates.

Two sources produce the same record:
- annotation 1.3 sidecars plus a profile declaration (synthetic generators). The declaration is the only place the
  HCF focus style and the meaning of "no focused element" come from, because annotation 1.3 carries neither.
- an `hcf-frames-v1` manifest written directly (reviewed real-app frames, kept outside the public repo).

Focus state follows tvbench-hcf-protocol-v1 section 3. Missing focus is `unknown`, never `verified_no_focus`.
Roles are assigned per layout family before any crop is made (protocol section 6).
Usage: hcf_frames.py build --declaration DECL.json --out frames.json SIDECAR.json [...]
"""
import argparse
import hashlib
from pathlib import Path

import research_queue as q
from annotation_schema_validation import validate_sidecar_structure
from hcf_metrics670 import clip_box_to_image
from hcf_outer_ring670 import _verified_profile

VERSION = 'hcf-frames-v1'
DECLARATION = 'hcf-profile-declaration-v1'
STATES = ('focused', 'verified_no_focus', 'focused_cue_obscured', 'unknown')
ROLES = ('train', 'calibration', 'development', 'sealed-test')
DEFAULT_ROLE_SHARES = (('train', 0.6), ('calibration', 0.1), ('development', 0.3))
FRAME_FIELDS = {'id', 'image', 'width', 'height', 'focusState', 'targetBox', 'visibility', 'controls', 'layoutId',
                'layoutFamily', 'app', 'resolution', 'role', 'focusStyle', 'profileEvidenceSHA256', 'source'}


def resolution_label(width, height):
    return {(1920, 1080): '1080p', (3840, 2160): '4K'}.get((width, height), f'{width}x{height}')


def role_for(family, shares=DEFAULT_ROLE_SHARES):
    """Deterministic role per layout family, so every frame and crop of a family shares one split."""
    value = int(hashlib.sha256(family.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    total = 0.0
    for role, share in shares:
        total += share
        if value < total:
            return role
    return shares[-1][0]


def load_declaration(path):
    doc = q.load(path)
    q.require(doc.get('version') == DECLARATION, 'declaration_version')
    q.require(doc.get('focusStyle') in ('high_contrast', 'standard', 'unknown'), 'declaration_focus_style')
    q.require(type(doc.get('noFocusMeansVerified')) is bool, 'declaration_no_focus_meaning')
    q.require(isinstance(doc.get('app'), str) and doc['app'], 'declaration_app')
    q.require(isinstance(doc.get('evidence'), str) and len(doc['evidence']) >= 12, 'declaration_evidence')
    return doc


def _box(bounds):
    return [float(bounds['x']), float(bounds['y']), float(bounds['width']), float(bounds['height'])]


def _focus_state(focused, width, height, no_focus_verified):
    if len(focused) > 1:
        return 'unknown', None, None
    if not focused:
        return ('verified_no_focus' if no_focus_verified else 'unknown'), None, None
    element = focused[0]
    raw = _box(element['boundsPixels'])
    visible = clip_box_to_image(raw, width, height)
    if element.get('occluded') or visible[2] <= 0 or visible[3] <= 0:
        return 'focused_cue_obscured', visible if visible[2] > 0 and visible[3] > 0 else None, None
    return 'focused', visible, 'clipped' if visible != raw else 'visible'


def frame_from_sidecar(sidecar_path, declaration, declaration_sha256, shares=DEFAULT_ROLE_SHARES):
    """Map one annotation 1.3 sidecar, and the image its `image.fileName` names, to an `hcf-frames-v1` record."""
    doc = q.load(sidecar_path)
    q.require(doc.get('schemaVersion') == '1.3', 'annotation_schema_1_3_required')
    validate_sidecar_structure(doc)
    image_path = Path(sidecar_path).parent / doc['image']['fileName']
    q.require(q.digest(image_path) == doc['imageSHA256'], 'sidecar_image_mismatch')
    width, height = doc['image']['pixelWidth'], doc['image']['pixelHeight']
    profile = doc['generatorProfile']
    family = str(profile['templateFamily'])
    candidates = [e for e in doc['elements'] if not e.get('excluded') and 'isFocused' in e['state']]
    focused = [e for e in candidates if e['state']['isFocused'] is True]
    state, target, visibility = _focus_state(focused, width, height, declaration['noFocusMeansVerified'])
    controls = [dict(id=e['id'], elementType=e['elementType'], box=clip_box_to_image(_box(e['boundsPixels']), width, height),
                     focused=e['state']['isFocused'] is True) for e in candidates]
    return dict(id=f"{family}-{profile['seed']}-{Path(sidecar_path).stem}", image=dict(path=q.relative(Path(image_path)), sha256=doc['imageSHA256']),
                width=width, height=height, focusState=state, targetBox=target, visibility=visibility,
                controls=[c for c in controls if c['box'][2] > 0 and c['box'][3] > 0],
                layoutId=f"{family}/{profile['seed']}", layoutFamily=family, app=declaration['app'],
                resolution=resolution_label(width, height), role=role_for(family, shares),
                focusStyle=declaration['focusStyle'], profileEvidenceSHA256=declaration_sha256, source='annotation-1.3')


def validate_frames(doc):
    """Check an `hcf-frames-v1` document, whichever source produced it."""
    q.require(isinstance(doc, dict) and doc.get('version') == VERSION, 'frames_version')
    frames = doc.get('frames')
    q.require(isinstance(frames, list) and frames, 'frames_missing')
    q.require(len({f['id'] for f in frames}) == len(frames), 'frames_duplicate_id')
    for f in frames:
        q.require(set(f) == FRAME_FIELDS, 'frame_fields:' + str(f.get('id')))
        q.check_pin(f['image'])
        q.require(f['focusState'] in STATES, 'frame_focus_state')
        q.require(f['role'] in ROLES, 'frame_role')
        q.require(type(f['width']) is int and type(f['height']) is int and f['width'] > 0 and f['height'] > 0, 'frame_size')
        q.require((f['targetBox'] is not None) == (f['focusState'] == 'focused') or f['focusState'] == 'focused_cue_obscured',
                  'frame_target_box')
        for c in f['controls']:
            q.require(set(c) == {'id', 'elementType', 'box', 'focused'} and len(c['box']) == 4, 'frame_control_fields')
    return frames


def profile_verified(frame):
    return _verified_profile(frame['focusStyle'], frame['profileEvidenceSHA256'])


def build(sidecars, declaration_path, shares=DEFAULT_ROLE_SHARES):
    declaration = load_declaration(declaration_path)
    sha = q.digest(declaration_path)
    frames = [frame_from_sidecar(s, declaration, sha, shares) for s in sorted(map(Path, sidecars))]
    doc = dict(version=VERSION, declaration=dict(path=q.relative(Path(declaration_path)), sha256=sha),
               counts={s: sum(f['focusState'] == s for f in frames) for s in STATES}, frames=frames)
    validate_frames(doc)
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['build', 'check'])
    parser.add_argument('paths', nargs='+', type=Path)
    parser.add_argument('--declaration', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.action == 'check':
        for path in args.paths:
            validate_frames(q.load(path))
        return
    q.require(args.declaration is not None and args.out is not None, 'build_requires_declaration_and_out')
    q.save(args.out, build(args.paths, args.declaration))


if __name__ == '__main__':
    main()
