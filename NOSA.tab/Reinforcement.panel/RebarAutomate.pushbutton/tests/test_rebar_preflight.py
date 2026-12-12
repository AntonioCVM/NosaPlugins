# -*- coding: utf-8 -*-
"""The preflight reads the bar sizes off the form and finds those the project has no bar type for (no Revit)."""
from __future__ import absolute_import, print_function, unicode_literals
import os
import sys
import unittest

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import rebar_preflight  # noqa: E402


class PreflightTests(unittest.TestCase):
    def test_diameters_come_from_dia_keys_only(self):
        values = {'bar_dia': 20, 'link_dia': 10.0, 'dia_x': 16, 'top_dia_x': 12, 'dowel_diameter': 25,
                  'link_spacing': 150, 'opening_diagonal_dia': 12, 'diagonal_spacing': 200,
                  'stirrup_dia': 0, 'starters': True, 'name': 'x'}
        self.assertEqual(rebar_preflight.diameter_values(values), [10.0, 12.0, 16.0, 20.0, 25.0])

    def test_booleans_and_text_are_ignored(self):
        self.assertEqual(rebar_preflight.diameter_values({'bar_dia': True, 'link_dia': u'10'}), [])

    def test_missing_diameters(self):
        have = {16.0, 20.0}
        found = rebar_preflight.missing_bar_diameters(
            object(), {'bar_dia': 20, 'link_dia': 10, 'dia_x': 16}, lambda doc, mm: object() if mm in have else None)
        self.assertEqual(found, [10.0])

    def test_nothing_missing(self):
        self.assertEqual(rebar_preflight.missing_bar_diameters(object(), {'bar_dia': 20}, lambda d, m: object()), [])

    def test_message_names_the_sizes(self):
        text = rebar_preflight.missing_message([10.0, 32.5])
        self.assertIn(u'10 mm, 32.5 mm', text)


if __name__ == '__main__':
    unittest.main()
