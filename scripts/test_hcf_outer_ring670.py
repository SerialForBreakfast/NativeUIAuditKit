"""Tests for resolution-normalized deterministic HCF proposer (`hcf_outer_ring670.py`)."""
import unittest
from PIL import Image, ImageDraw

import hcf_outer_ring670 as hor

SHA = 'a' * 64


class HCFOuterRingProposerTests(unittest.TestCase):
    def _draw_ring_scene(self, size, body_box, ring_inset):
        w, h = size
        im = Image.new('RGB', (w, h), (22, 24, 30))
        draw = ImageDraw.Draw(im)
        bx, by, bw, bh = body_box
        # Draw white outer HCF ring around dark inner moat
        rx1 = max(0, bx - ring_inset)
        ry1 = max(0, by - ring_inset)
        rx2 = min(w - 1, bx + bw + ring_inset)
        ry2 = min(h - 1, by + bh + ring_inset)
        ring_w = max(4, round(8 * h / 2160.0))
        draw.rectangle([rx1, ry1, rx2, ry2], fill=(248, 248, 250))
        # Dark moat between ring and control body
        draw.rectangle([rx1 + ring_w, ry1 + ring_w, rx2 - ring_w, ry2 - ring_w], fill=(12, 12, 16))
        # Control artwork inside body
        draw.rectangle([bx, by, bx + bw, by + bh], fill=(90, 120, 160))
        return im

    def test_profile_gate_refuses_unverified_or_standard(self):
        im = Image.new('RGB', (640, 360), (0, 0, 0))
        for style, sha in [('standard', SHA), ('unknown', SHA), ('high_contrast', ''), ('high_contrast', 'bad')]:
            out = hor.analyze_image(im, style, sha)
            self.assertEqual(out['state'], 'profile_unverified')
            self.assertEqual(out['candidates'], [])

    def test_4k_and_1080p_proportional_body_recovery(self):
        im4k = self._draw_ring_scene((3840, 2160), (600, 400, 500, 340), round(0.0135 * 2160))
        im1080 = self._draw_ring_scene((1920, 1080), (300, 200, 250, 170), round(0.0135 * 1080))
        r4k = hor.analyze_image(im4k, 'high_contrast', SHA)
        r1080 = hor.analyze_image(im1080, 'high_contrast', SHA)
        self.assertEqual(len(r4k['candidates']), 1)
        self.assertEqual(len(r1080['candidates']), 1)
        b4k = r4k['candidates'][0]['bounds']
        b1080 = r1080['candidates'][0]['bounds']
        self.assertEqual(r4k['candidates'][0]['proposal_kind'], 'ring')
        self.assertEqual(r1080['candidates'][0]['proposal_kind'], 'ring')
        for i, exp in enumerate((600.0, 400.0, 500.0, 340.0)):
            self.assertLessEqual(abs(b4k[i] - exp), 4.0)
        for i, exp in enumerate((300.0, 200.0, 250.0, 170.0)):
            self.assertLessEqual(abs(b1080[i] - exp), 3.0)

    def test_clipped_edge_ring_and_filled_pill_and_solid_white_card_rejection(self):
        # Solid white poster with no dark moat must NOT emit a ring proposal
        im_solid = Image.new('RGB', (1920, 1080), (20, 20, 25))
        d = ImageDraw.Draw(im_solid)
        d.rectangle([200, 200, 500, 620], fill=(245, 245, 245))  # bright solid card (no moat)
        # Settings filled white pill (aspect >= 3)
        d.rectangle([900, 300, 1500, 380], fill=(248, 248, 250))
        # Clipped left-edge ring touching x=0
        inset = round(0.0135 * 1080)
        d.rectangle([0, 700 - inset, 320 + inset, 880 + inset], fill=(248, 248, 250))
        d.rectangle([0, 700 - inset + 4, 320 + inset - 4, 880 + inset - 4], fill=(12, 12, 16))
        d.rectangle([0, 700, 320, 880], fill=(80, 110, 150))

        out = hor.analyze_image(im_solid, 'high_contrast', SHA)
        kinds = sorted(c['proposal_kind'] for c in out['candidates'])
        self.assertEqual(kinds, ['filled_row', 'ring'])
        clipped_ring = next(c for c in out['candidates'] if c['proposal_kind'] == 'ring')
        self.assertTrue(clipped_ring['clipped'])


if __name__ == '__main__':
    unittest.main()
