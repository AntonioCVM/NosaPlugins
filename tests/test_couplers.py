# -*- coding: utf-8 -*-
"""T8.52 mechanical couplers (no Revit)."""
from __future__ import absolute_import, division, print_function, unicode_literals
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
from nosa_utils import couplers  # noqa: E402


def test_types_and_marks():
    assert couplers.type_name(20.0) == u'H20' and couplers.type_name(50.0) is None
    assert couplers.mark_with_end_prep(u'03', True) == u'E03'
    assert couplers.mark_with_end_prep(u'E03', True) == u'E03'
    assert couplers.mark_with_end_prep(u'E03', False) == u'03'
    assert couplers.mark_with_end_prep(u'', True) == u''


def test_joints():
    assert couplers.joints_mm([3000.0, 6000.0], 75.0) == [3575.0, 6575.0]


def test_butt_cuts_meet_at_the_lap_centres():
    from nosa_utils import couplers
    runs = couplers.butt_cuts([(0.0, 12000.0), (11000.0, 23000.0), (22000.0, 30000.0)])
    assert runs == [(0.0, 11500.0), (11500.0, 22500.0), (22500.0, 30000.0)]
    assert couplers.butt_cuts([(0.0, 5000.0)]) == [(0.0, 5000.0)]
    assert couplers.butt_cuts([(0.0, 5000.0), (5000.0, 9000.0)]) == [(0.0, 5000.0), (5000.0, 9000.0)]


def test_butt_pieces_for_a_wall_bar():
    from nosa_utils import couplers
    assert couplers.butt_pieces(9000.0, 12000.0) == [(0.0, 9000.0)]
    runs = couplers.butt_pieces(20000.0, 12000.0)
    assert runs == [(0.0, 10000.0), (10000.0, 20000.0)]
    runs = couplers.butt_pieces(25010.0, 12000.0)
    assert len(runs) == 3 and all(b - a <= 12000.0 for a, b in runs) and runs[-1][1] == 25010.0
    assert runs[0][1] % 25.0 == 0.0 and runs[1][0] == runs[0][1]


def test_butt_joints_are_the_lap_centres_only():
    assert couplers.butt_joints([(0.0, 12000.0), (11000.0, 23000.0), (23050.0, 30000.0)]) == [11500.0]
    assert couplers.butt_joints([(0.0, 5000.0)]) == []


def _bar(x0, x1, y=0.0):
    sign = 1.0 if x1 > x0 else -1.0
    return (((x0, y, 0.0), (sign, 0.0, 0.0)), ((x1, y, 0.0), (-sign, 0.0, 0.0)))


def test_any_end_may_meet_any_end():
    # Revit 2026, continuous beam: two runs drawn from the joint outwards, then two drawn towards it
    assert couplers.touching_ends([_bar(3000.0, -175.0)], [_bar(3000.0, 7675.0)], 0.1) == (0, 0)
    assert couplers.touching_ends([_bar(3000.0, 7675.0)], [_bar(12175.0, 7675.0)], 0.1) == (1, 1)
    assert couplers.touching_ends([_bar(0.0, 3000.0)], [_bar(3000.0, 6000.0)], 0.1) == (1, 0)


def test_sets_that_do_not_match_bar_for_bar_are_not_joined():
    a = [_bar(0.0, 3000.0, 0.0), _bar(0.0, 3000.0, 200.0)]
    assert couplers.touching_ends(a, [_bar(3000.0, 6000.0, 0.0)], 0.1) is None
    assert couplers.touching_ends(a, [_bar(3000.0, 6000.0, 0.0), _bar(3000.0, 6000.0, 400.0)], 0.1) is None
    # same point, same direction (two bars on top of each other) is not a joint
    assert couplers.touching_ends([_bar(0.0, 3000.0)], [_bar(0.0, 3000.0)], 0.1) is None
