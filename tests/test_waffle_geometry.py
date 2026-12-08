# -*- coding: utf-8 -*-
"""waffle_geometry (Block 21b): boundary loop chaining and void-in-region tests."""
from __future__ import absolute_import, division, print_function, unicode_literals
import math
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_WS_LIB = os.path.join(_HERE, '..', 'NOSA.tab', 'Structures.panel', 'Elements.pulldown',
                       'WaffleSlab.pushbutton', 'lib')
sys.path.insert(0, os.path.join(_HERE, '..', 'lib'))
from nosa_utils.bootstrap import load_module  # noqa: E402

geom = load_module('test_waffle_geometry_mod', os.path.join(_WS_LIB, 'waffle_geometry.py'))

TOL = 1e-3


def _segments(poly):
    n = len(poly)
    return [(poly[i], poly[(i + 1) % n]) for i in range(n)]


class ChainLoopsTest(unittest.TestCase):

    def _assert_closed_loop(self, segments, loop):
        oriented = []
        for idx, rev in loop:
            a, b = segments[idx]
            oriented.append((b, a) if rev else (a, b))
        for k in range(len(oriented)):
            end = oriented[k][1]
            start = oriented[(k + 1) % len(oriented)][0]
            self.assertAlmostEqual(end[0], start[0], places=6)
            self.assertAlmostEqual(end[1], start[1], places=6)

    def test_shuffled_and_partly_reversed_rectangle(self):
        a, b, c, d = (0.0, 0.0), (10.0, 0.0), (10.0, 5.0), (0.0, 5.0)
        segments = [(c, d), (b, a), (b, c), (a, d)]
        loops = geom.chain_loops(segments, TOL)
        self.assertEqual(len(loops), 1)
        self.assertEqual(sorted(i for i, _ in loops[0]), [0, 1, 2, 3])
        self._assert_closed_loop(segments, loops[0])

    def test_l_shape(self):
        poly = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]
        segs = _segments(poly)
        segments = [segs[3], (segs[0][1], segs[0][0]), segs[5], segs[1],
                    (segs[4][1], segs[4][0]), segs[2]]
        loops = geom.chain_loops(segments, TOL)
        self.assertEqual(len(loops), 1)
        self.assertEqual(len(loops[0]), 6)
        self._assert_closed_loop(segments, loops[0])

    def test_rectangle_with_inner_hole(self):
        outer = _segments([(0, 0), (20, 0), (20, 20), (0, 20)])
        hole = _segments([(8, 8), (12, 8), (12, 12), (8, 12)])
        segments = [hole[0], outer[2], outer[0], (hole[2][1], hole[2][0]),
                    outer[1], hole[1], (outer[3][1], outer[3][0]), hole[3]]
        loops = geom.chain_loops(segments, TOL)
        self.assertEqual(len(loops), 2)
        groups = sorted(sorted(i for i, _ in loop) for loop in loops)
        self.assertEqual(groups, [[0, 3, 5, 7], [1, 2, 4, 6]])
        for loop in loops:
            self._assert_closed_loop(segments, loop)

    def test_endpoints_within_tolerance_chain(self):
        segments = [((0, 0), (10, 0)), ((10.0004, 0), (10, 5)),
                    ((10, 5), (0, 5)), ((0, 5.0003), (0, 0))]
        loops = geom.chain_loops(segments, TOL)
        self.assertEqual(len(loops), 1)

    def test_open_chain_returns_none(self):
        segments = [((0, 0), (10, 0)), ((10, 0), (10, 5)), ((10, 5), (0, 5))]
        self.assertIsNone(geom.chain_loops(segments, TOL))

    def test_branching_returns_none(self):
        segments = _segments([(0, 0), (10, 0), (10, 5), (0, 5)]) + [((10, 0), (15, 0))]
        self.assertIsNone(geom.chain_loops(segments, TOL))

    def test_empty_returns_none(self):
        self.assertIsNone(geom.chain_loops([], TOL))


class PolygonAreaTest(unittest.TestCase):

    def test_sign_and_value(self):
        ccw = [(0, 0), (2, 0), (2, 3), (0, 3)]
        self.assertAlmostEqual(geom.polygon_area(ccw), 6.0)
        self.assertAlmostEqual(geom.polygon_area(list(reversed(ccw))), -6.0)

    def test_l_shape_area(self):
        poly = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]
        self.assertAlmostEqual(geom.polygon_area(poly), 64.0)


class SegmentsIntersectTest(unittest.TestCase):

    def test_crossing(self):
        self.assertTrue(geom.segments_intersect((0, 0), (2, 2), (0, 2), (2, 0)))

    def test_touching_end(self):
        self.assertTrue(geom.segments_intersect((0, 0), (2, 0), (2, 0), (2, 2)))

    def test_collinear_overlap(self):
        self.assertTrue(geom.segments_intersect((0, 0), (3, 0), (2, 0), (5, 0)))

    def test_disjoint(self):
        self.assertFalse(geom.segments_intersect((0, 0), (1, 0), (2, 0), (3, 0)))
        self.assertFalse(geom.segments_intersect((0, 0), (1, 1), (0, 1), (0.4, 0.9)))


class RectInsideRegionTest(unittest.TestCase):
    SQUARE = [(0, 0), (20, 0), (20, 20), (0, 20)]
    L_SHAPE = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]

    def test_inside_rect(self):
        self.assertTrue(geom.rect_inside_region(2, 2, 6, 6, self.SQUARE, []))

    def test_crossing_l_reentrant_corner(self):
        self.assertFalse(geom.rect_inside_region(3, 3, 5, 5, self.L_SHAPE, []))

    def test_reflex_vertex_inside_rect_with_all_corners_inside(self):
        notched = [(0, 0), (10, 0), (10, 10), (5.5, 10), (5, 4), (4.5, 10), (0, 10)]
        for cx, cy in [(2, 2), (8, 2), (8, 8), (2, 8)]:
            self.assertTrue(geom.point_in_polygon(cx, cy, notched))
        self.assertFalse(geom.rect_inside_region(2, 2, 8, 8, notched, []))

    def test_touching_edge(self):
        self.assertFalse(geom.rect_inside_region(0, 2, 3, 4, self.SQUARE, []))
        self.assertFalse(geom.rect_inside_region(17, 17, 20, 19, self.SQUARE, []))

    def test_overlapping_hole(self):
        hole = [(8, 8), (12, 8), (12, 12), (8, 12)]
        self.assertFalse(geom.rect_inside_region(5, 5, 9, 9, self.SQUARE, [hole]))
        self.assertTrue(geom.rect_inside_region(1, 1, 5, 5, self.SQUARE, [hole]))

    def test_small_hole_fully_inside_rect(self):
        hole = [(9, 9), (11, 9), (11, 11), (9, 11)]
        self.assertFalse(geom.rect_inside_region(5, 5, 15, 15, self.SQUARE, [hole]))

    def test_crossing_oblique_edge(self):
        triangle = [(0, 0), (10, 0), (0, 10)]
        self.assertTrue(geom.rect_inside_region(1, 1, 4, 4, triangle, []))
        self.assertFalse(geom.rect_inside_region(2, 2, 6, 5, triangle, []))

    def test_degenerate_outer(self):
        self.assertFalse(geom.rect_inside_region(1, 1, 2, 2, [], []))


class PolygonInsidePolygonTest(unittest.TestCase):
    OUTER = [(0, 0), (20, 0), (20, 20), (0, 20)]

    def test_inside(self):
        hole = [(8, 8), (12, 8), (12, 12), (8, 12)]
        self.assertTrue(geom.polygon_inside_polygon(hole, self.OUTER))

    def test_crossing(self):
        hole = [(15, 8), (25, 8), (25, 12), (15, 12)]
        self.assertFalse(geom.polygon_inside_polygon(hole, self.OUTER))

    def test_touching_edge(self):
        hole = [(16, 8), (20, 8), (20, 12), (16, 12)]
        self.assertFalse(geom.polygon_inside_polygon(hole, self.OUTER))

    def test_outside(self):
        hole = [(30, 30), (32, 30), (32, 32), (30, 32)]
        self.assertFalse(geom.polygon_inside_polygon(hole, self.OUTER))


class PolygonsOverlapTest(unittest.TestCase):
    A = [(0, 0), (4, 0), (4, 4), (0, 4)]

    def test_disjoint(self):
        b = [(6, 6), (8, 6), (8, 8), (6, 8)]
        self.assertFalse(geom.polygons_overlap(self.A, b))

    def test_crossing(self):
        b = [(2, 2), (6, 2), (6, 6), (2, 6)]
        self.assertTrue(geom.polygons_overlap(self.A, b))

    def test_nested(self):
        b = [(1, 1), (3, 1), (3, 3), (1, 3)]
        self.assertTrue(geom.polygons_overlap(self.A, b))
        self.assertTrue(geom.polygons_overlap(b, self.A))


class RectCircleOverlapTest(unittest.TestCase):

    def test_circle_inside_rect(self):
        self.assertTrue(geom.rect_circle_overlap(0, 0, 1, 1, 0.5, 0.5, 0.1))

    def test_far(self):
        self.assertFalse(geom.rect_circle_overlap(0, 0, 1, 1, 10, 10, 1))

    def test_touching_exactly_is_not_overlap(self):
        self.assertFalse(geom.rect_circle_overlap(0, 0, 1, 1, 2, 0.5, 1.0))

    def test_edge_inside_radius(self):
        self.assertTrue(geom.rect_circle_overlap(0, 0, 1, 1, 2, 0.5, 1.01))

    def test_corner_diagonal(self):
        self.assertTrue(geom.rect_circle_overlap(0, 0, 1, 1, 2, 2, 1.5))
        self.assertFalse(geom.rect_circle_overlap(0, 0, 1, 1, 2, 2, 1.4))


_FT = 1.0 / 304.8


def _legacy_void_walk(outer, holes, min_x, max_x, min_y, max_y, grid_mm, rib_mm,
                      has_curves):
    """Copy of the pre-Block-25 WaffleSlabBuilder._void_positions walk (no zones)."""
    arc_tol = 0.5 * _FT
    touch = 0.01 * _FT
    grid_spacing_ft = grid_mm * _FT
    void_dim = grid_mm - rib_mm
    void_dim_ft = void_dim * _FT
    margin = (rib_mm * _FT) + (void_dim_ft / 2.0)
    half = void_dim_ft / 2.0 + rib_mm * _FT
    if has_curves:
        half += arc_tol + touch
    half -= touch
    out = []
    void_y = min_y + grid_spacing_ft / 2.0 + margin
    while void_y < max_y - margin:
        void_x = min_x + grid_spacing_ft / 2.0 + margin
        while void_x < max_x - margin:
            if geom.rect_inside_region(void_x - half, void_y - half,
                                       void_x + half, void_y + half, outer, holes):
                out.append((void_x, void_y))
            void_x += grid_spacing_ft
        void_y += grid_spacing_ft
    return out


class PlanVoidsTest(unittest.TestCase):
    SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]

    def _plan(self, zones):
        return geom.plan_voids(self.SQUARE, [], 0.0, 10.0, 0.0, 10.0,
                               1.0, 0.9, 0.1, 0.0, 0.0, zones)

    def test_square_no_zones(self):
        voids = self._plan([])
        self.assertEqual(len(voids), 81)
        for x, y in voids:
            self.assertTrue(geom.rect_inside_region(x - 0.45, y - 0.45, x + 0.45, y + 0.45,
                                                    self.SQUARE, []))

    def test_zone_excludes_voids_whose_square_overlaps(self):
        all_voids = self._plan([])
        voids = self._plan([(5.0, 5.0, 1.0)])
        self.assertEqual(len(voids), 72)
        excluded = [v for v in all_voids if v not in voids]
        self.assertEqual(len(excluded), 9)
        # centre outside the radius but the void edge inside it
        edge_case = [v for v in excluded
                     if abs(v[0] - 6.05) < 1e-6 and abs(v[1] - 5.05) < 1e-6]
        self.assertEqual(len(edge_case), 1)
        cx, cy = edge_case[0]
        self.assertGreater(math.hypot(cx - 5.0, cy - 5.0), 1.0)
        for x, y in voids:
            self.assertFalse(geom.rect_circle_overlap(x - 0.45, y - 0.45, x + 0.45, y + 0.45,
                                                      5.0, 5.0, 1.0))

    def _feet_args(self, grid_mm, rib_mm, has_curves):
        pad = (0.5 * _FT + 0.01 * _FT) if has_curves else 0.0
        return (grid_mm * _FT, (grid_mm - rib_mm) * _FT, rib_mm * _FT, pad, 0.01 * _FT)

    def test_matches_legacy_walk_bit_for_bit(self):
        l_shape = [(x * _FT, y * _FT) for x, y in
                   [(0, 0), (12345, 0), (12345, 5100), (5100, 5100), (5100, 9870), (0, 9870)]]
        hole = [(x * _FT, y * _FT) for x, y in
                [(1500, 1500), (2600, 1500), (2600, 2700), (1500, 2700)]]
        ext = (0.0, 12345 * _FT, 0.0, 9870 * _FT)
        for has_curves in (False, True):
            legacy = _legacy_void_walk(l_shape, [hole], ext[0], ext[1], ext[2], ext[3],
                                       800, 120, has_curves)
            grid, void_dim, rib, pad, eps = self._feet_args(800, 120, has_curves)
            new = geom.plan_voids(l_shape, [hole], ext[0], ext[1], ext[2], ext[3],
                                  grid, void_dim, rib, pad, eps, [])
            self.assertTrue(len(legacy) > 0)
            self.assertEqual(legacy, new)


class ArcStepsTest(unittest.TestCase):

    def test_sagitta_within_tolerance(self):
        radius = 5000.0
        angle = math.pi / 2.0
        tol = 0.5
        steps = geom.arc_steps(radius, angle, tol)
        sagitta = radius * (1.0 - math.cos(angle / steps / 2.0))
        self.assertLessEqual(sagitta, tol + 1e-9)
        self.assertGreaterEqual(steps, 2)
        self.assertLessEqual(steps, 720)

    def test_tolerance_not_smaller_than_radius(self):
        self.assertEqual(geom.arc_steps(0.4, math.pi, 0.5), 8)

    def test_minimum_two_steps(self):
        self.assertEqual(geom.arc_steps(5000.0, 0.001, 0.5), 2)


if __name__ == '__main__':
    unittest.main()
