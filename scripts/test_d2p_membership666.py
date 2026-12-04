"""Offline tests for the D2p picture-label rule. Run: .venv-yolo/bin/python -B -m pytest -q scripts/test_d2p_membership666.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d2p_membership666 as d2p  # noqa: E402


def element(eid, layout, art, body, focused=False):
    return dict(element_id=eid, is_focused=focused, pixel_bounds=layout, artwork_geometry=dict(pixel_bounds=art),
                rendered_body_geometry=dict(availability='measured', source='native_body_presentation_layer', full_pixel_bounds=body))


def row(path, controls, w=3840, h=2160):
    return dict(id='r', image=dict(path=path), width=w, height=h, controls=controls)


CARD = [100, 100, 500, 750]; ART = [100, 100, 500, 525]


def meta(focused_body=None, focus=False):
    base = [element('poster-0', CARD, ART, ART), element('poster-1', [700, 100, 500, 750], [700, 100, 500, 525], [700, 100, 500, 525])]
    fs = [element('poster-0', CARD, ART, focused_body or ART, focused=focus), base[1]]
    return dict(baseline_scene=dict(elements=base), focused_scene=dict(focused_element_id='poster-0' if focus else None, elements=fs))


def test_unfocused_artwork_becomes_picture():
    r = row('x/synth-0_unfocused.png', [dict(id='e000_poster-0', bounds=CARD, **{'class': 'cell'}),
                                         dict(id='e001_poster-1', bounds=[700, 100, 500, 750], **{'class': 'cell'})])
    pics, stats = d2p.pictures_for_row(r, meta())
    assert [p['bounds'] for p in pics] == [ART, [700, 100, 500, 525]] and stats['added'] == 2
    assert all(p['class'] == 'picture' for p in pics)


def test_focused_artwork_uses_measured_scale():
    r = row('x/synth-0_focused.png', [dict(id='e000_poster-0', bounds=CARD, **{'class': 'cell'})])
    pics, stats = d2p.pictures_for_row(r, meta(focused_body=[60, 60, 580, 609], focus=True))
    assert stats['focused_scaled'] == 1 and pics[0]['bounds'] == [60.0, 60.0, 580.0, 609.0]


def test_focused_artwork_already_measured_is_not_scaled_twice():
    m = meta(focused_body=[60, 60, 580, 830], focus=True)
    m['focused_scene']['elements'][0]['artwork_geometry']['pixel_bounds'] = [60, 60, 580, 830]
    r = row('x/synth-0_focused.png', [dict(id='e000_poster-0', bounds=CARD, **{'class': 'cell'})])
    pics, stats = d2p.pictures_for_row(r, m)
    assert pics[0]['bounds'] == [60.0, 60.0, 580.0, 830.0] and stats['focused_already_presentation'] == 1


def test_focused_without_measurement_adds_nothing():
    m = meta(focus=True); m['focused_scene']['elements'][0]['rendered_body_geometry'] = dict(availability='unavailable')
    r = row('x/synth-0_focused.png', [dict(id='e000_poster-0', bounds=CARD, **{'class': 'cell'})])
    pics, stats = d2p.pictures_for_row(r, m)
    assert pics == [] and stats['focused_body_unmeasured'] == 1


def test_excluded_element_gets_no_picture():
    r = row('x/synth-0_unfocused.png', [dict(id='e000_poster-0', bounds=CARD, **{'class': 'cell'})])
    pics, stats = d2p.pictures_for_row(r, meta())
    assert len(pics) == 1 and stats['element_not_in_row'] == 1


def test_artwork_outside_element_is_rejected():
    m = meta(); m['baseline_scene']['elements'][0]['artwork_geometry']['pixel_bounds'] = [50, 100, 500, 525]
    r = row('x/synth-0_unfocused.png', [dict(id='e000_poster-0', bounds=CARD, **{'class': 'cell'})])
    pics, stats = d2p.pictures_for_row(r, m)
    assert pics == [] and stats['artwork_outside_element'] == 1


def test_mostly_clipped_artwork_is_dropped():
    card = [3600, 100, 500, 750]; art = [3600, 100, 500, 525]
    m = dict(baseline_scene=dict(elements=[element('poster-0', card, art, art)]), focused_scene=dict(elements=[]))
    r = row('x/synth-0_unfocused.png', [dict(id='e000_poster-0', bounds=card, **{'class': 'cell'})])
    pics, stats = d2p.pictures_for_row(r, m)
    assert pics == [] and stats['clipped'] == 1


def test_sidecar_path():
    assert str(d2p.sidecar('a/synth-3_focused.png')) == 'a/synth-3_metadata.json'
    assert d2p.sidecar('a/img_000.png') is None
