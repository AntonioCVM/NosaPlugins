# -*- coding: utf-8 -*-
"""rebar_preview_shapes (Block 18a): the stair preview copies a run holding Revit objects without deepcopy."""
from __future__ import absolute_import, division, print_function, unicode_literals
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_RA_LIB = os.path.join(_HERE, '..', 'NOSA.tab', 'Reinforcement.panel', 'RebarAutomate.pushbutton', 'lib')
sys.path.insert(0, os.path.join(_HERE, '..', 'lib'))
if _RA_LIB not in sys.path:
    sys.path.insert(0, _RA_LIB)
from nosa_utils.bootstrap import load_module  # noqa: E402

shapes_mod = load_module('test_stair_preview_copy_shapes', os.path.join(_RA_LIB, 'rebar_preview_shapes.py'))


class _NoDeepCopy(object):
    """Stands in for a Revit element: deepcopy fails on it."""

    def __deepcopy__(self, memo):
        raise TypeError('cannot deepcopy a Revit object')


class PlainCopyTest(unittest.TestCase):

    def test_copies_dicts_and_lists_and_shares_objects(self):
        obj = _NoDeepCopy()
        original = {'a': 1.0, 'pts': [(0.0, 1.0), (2.0, 3.0)], 'element': obj,
                    'upper': {'x': 5.0, 'element': obj}}
        result = shapes_mod._plain_copy(original)
        self.assertEqual(result, original)
        self.assertIsNot(result, original)
        self.assertIsNot(result['pts'], original['pts'])
        self.assertIsNot(result['upper'], original['upper'])
        self.assertIs(result['element'], obj)
        self.assertIs(result['upper']['element'], obj)
        result['upper']['x'] = 99.0
        self.assertEqual(original['upper']['x'], 5.0)


class StairSectionCopyTest(unittest.TestCase):

    def test_run_with_revit_objects_draws_and_is_left_unchanged(self):
        run = shapes_mod.typical_stair_flight()
        run['element'] = _NoDeepCopy()
        run['upper']['element'] = _NoDeepCopy()
        before = shapes_mod._plain_copy(run)
        shapes = shapes_mod.stair_section_shapes(run, 30, 12, 150, 10, 200, 10, 200, 500, ubar_dia=12)
        self.assertIsInstance(shapes, list)
        self.assertTrue(shapes)
        self.assertEqual(run, before)


if __name__ == '__main__':
    unittest.main()
