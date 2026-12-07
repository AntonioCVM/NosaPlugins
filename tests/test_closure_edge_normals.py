# -*- coding: utf-8 -*-
"""floor_rebar closure U-bars (T11b): bar and link normals square to their plane on oblique edges."""
from __future__ import absolute_import, division, print_function, unicode_literals
import math
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, '..', 'lib'))
from nosa_utils.bootstrap import load_module  # noqa: E402

floor_rebar = load_module('test_floor_rebar_normals', os.path.join(
    _HERE, '..', 'NOSA.tab', 'Reinforcement.panel', 'RebarAutomate.pushbutton', 'lib', 'floor_rebar.py'))


class _XYZ(object):
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = x, y, z


class _DB(object):
    XYZ = _XYZ


def _edge(unit_dir, inward_normal):
    return floor_rebar._ClosureEdge((0.0, 0.0), (unit_dir[0] * 1000.0, unit_dir[1] * 1000.0), unit_dir, 1000.0,
                                    inward_normal, False, 400.0, 200.0, 0.1, 0.9, None, None, _DB, None, None)


def _dot(v, w):
    return v.X * w[0] + v.Y * w[1] + v.Z * w[2]


class ClosureEdgeNormalsTest(unittest.TestCase):

    def test_square_edge_keeps_its_old_normals(self):
        e = _edge((0.0, 1.0), (1.0, 0.0))
        self.assertIs(e.bar_normal, e.normal_vec)
        self.assertIs(e.link_normal, e.leg_dir)

    def test_oblique_edge_with_snapped_leg(self):
        a = math.radians(30.0)
        unit_dir = (math.sin(a), math.cos(a))                # mostly along Y
        e = _edge(unit_dir, (1.0, 0.0))                      # leg snapped to +X
        # the U-bar lies in the plane of Z and its leg: its normal is square to both
        self.assertAlmostEqual(_dot(e.bar_normal, (1.0, 0.0, 0.0)), 0.0)
        self.assertAlmostEqual(_dot(e.bar_normal, (0.0, 0.0, 1.0)), 0.0)
        self.assertGreater(_dot(e.bar_normal, unit_dir + (0.0,)), 0.0)
        # the closed link lies in the plane of Z and the edge
        self.assertAlmostEqual(_dot(e.link_normal, unit_dir + (0.0,)), 0.0)
        self.assertGreater(_dot(e.link_normal, (1.0, 0.0, 0.0)), 0.0)
        # a set keeps the edge direction (ui.py sends it to a varying set)
        self.assertAlmostEqual(_dot(e.normal_vec, unit_dir + (0.0,)), 1.0)


if __name__ == '__main__':
    unittest.main()
