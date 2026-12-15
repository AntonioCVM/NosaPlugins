# -*- coding: utf-8 -*-
import math
import os
import sys
import unittest

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils import qr_encoder, qr_vector  # noqa: E402

REVIT_SHORT_CURVE_MM = 0.7804
DIRECT = (u'https://contoso.sharepoint.com/Shared%20Documents/Shared%20Data/1.%20Projects/'
          u'12345%20-%20Example%20House/3.%20Published/CURRENT')
COPY_LINK = u'https://contoso.sharepoint.com/:f:/s/Projects/Eabcdefghijklmnopqrstu?e=abc123'
LONG = DIRECT + u'/' + u'x' * 150


def _angles(points):
    n = len(points)
    result = []
    for i in range(n):
        dx = points[(i + 1) % n][0] - points[i][0]
        dy = points[(i + 1) % n][1] - points[i][1]
        result.append(math.atan2(dy, dx))
    return result


class LogoTests(unittest.TestCase):
    def test_every_edge_is_long_enough_for_revit(self):
        for width in (3.8, 4.1, 5.0, 6.0):
            polygon = qr_vector.logo_polygon(width)
            self.assertIsNotNone(polygon, width)
            for i in range(len(polygon)):
                a, b = polygon[i], polygon[(i + 1) % len(polygon)]
                self.assertGreaterEqual(math.hypot(b[0] - a[0], b[1] - a[1]), REVIT_SHORT_CURVE_MM + 0.05)

    def test_polygon_is_simple_and_close_to_the_logo(self):
        for width in (3.8, 4.1, 6.0):
            polygon = qr_vector.logo_polygon(width)
            self.assertTrue(qr_vector.is_simple(polygon))
            scale = width / 303.0
            ideal = abs(qr_vector._area([(x * scale, y * scale) for x, y in qr_vector._LOGO]))
            self.assertAlmostEqual(abs(qr_vector._area(polygon)) / ideal, 1.0, delta=0.06)

    def test_edge_directions_are_kept(self):
        width = 4.1
        scale = width / 303.0
        before = _angles([(x * scale, y * scale) for x, y in qr_vector._LOGO])
        after = _angles([(x, -y) for x, y in qr_vector.logo_polygon(width)])
        for a, b in zip(before, after):
            self.assertAlmostEqual(math.sin(a - b), 0.0, delta=0.02)

    def test_too_small_logo_is_refused(self):
        self.assertIsNone(qr_vector.logo_polygon(2.5))


class LayoutTests(unittest.TestCase):
    def test_layout_matches_the_plain_symbol(self):
        for ecc in (u'L', u'M'):
            self.assertEqual(qr_encoder.encode_layout(DIRECT, ecc)['modules'], qr_encoder.encode(DIRECT, ecc))

    def test_every_data_module_has_a_codeword_and_block(self):
        layout = qr_encoder.encode_layout(DIRECT, u'L')
        owned = {c for row in layout['codeword_at'] for c in row if c is not None}
        self.assertEqual(len(owned), len(layout['block_of']))
        self.assertEqual(set(layout['block_of']), set(range(layout['blocks'])))


class PlanTests(unittest.TestCase):
    def test_a_mid_length_link_uses_l_correction_with_a_logo(self):
        plan = qr_vector.plan(DIRECT)
        self.assertTrue(plan.ok)
        self.assertEqual((plan.modules, plan.ecc), (41, u'L'))
        self.assertTrue(plan.geometry['logo'])

    def test_a_short_link_keeps_m_correction(self):
        plan = qr_vector.plan(COPY_LINK)
        self.assertTrue(plan.ok)
        self.assertEqual(plan.ecc, u'M')
        self.assertLessEqual(plan.modules, 41)

    def test_a_long_link_is_refused_with_a_reason(self):
        plan = qr_vector.plan(LONG)
        self.assertFalse(plan.ok)
        self.assertIsNone(plan.geometry)
        self.assertIn(u'shorter link', plan.message)

    def test_the_logo_leaves_error_correction_in_reserve(self):
        for url in (DIRECT, COPY_LINK):
            plan = qr_vector.plan(url)
            layout = qr_encoder.encode_layout(url, plan.ecc)
            width = plan.geometry['logo_width_mm'] / plan.module_mm
            radius = qr_vector.LOGO_CIRCUMRADIUS * width + qr_vector.LOGO_CLEARANCE_MODULES
            self.assertTrue(all(c <= layout['ec_per_block'] // 2 - qr_vector.ECC_SAFETY_CODEWORDS
                                for c in qr_vector.damaged_codewords(layout, radius)))

    def test_no_dot_under_the_logo_and_none_outside_the_square(self):
        plan = qr_vector.plan(DIRECT)
        geometry = plan.geometry
        half = geometry['size_mm'] / 2.0
        logo_half = geometry['logo_width_mm'] / 2.0
        for x, y, radius in geometry['dots']:
            self.assertLessEqual(abs(x) + radius, half + 1e-6)
            self.assertLessEqual(abs(y) + radius, half + 1e-6)
            self.assertGreater(math.hypot(x, y), logo_half)

    def test_dots_are_drawable_and_do_not_overlap(self):
        geometry = qr_vector.plan(DIRECT).geometry
        smallest = min(radius for _x, _y, radius in geometry['dots'])
        self.assertGreater(math.pi * smallest, REVIT_SHORT_CURVE_MM + 0.02)
        self.assertLessEqual(2 * smallest, geometry['module_mm'] + 1e-6)

    def test_three_finder_rings(self):
        geometry = qr_vector.plan(DIRECT).geometry
        self.assertEqual(len(geometry['rings']), 3)
        self.assertEqual(len(geometry['eyes']), 3)


if __name__ == '__main__':
    unittest.main()
