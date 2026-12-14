# -*- coding: utf-8 -*-
import os
import sys
import unittest

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils.name_filters import name_filters_match  # noqa: E402


class NameFiltersMatchTests(unittest.TestCase):
    def test_family_filter_ignores_the_type_name(self):
        self.assertFalse(name_filters_match(u'rectangular column', u'wall 300', u'wall', u''))

    def test_type_filter_ignores_the_family_name(self):
        self.assertFalse(name_filters_match(u'concrete wall', u'600 x 300', u'', u'wall'))

    def test_both_filters_must_hold(self):
        self.assertTrue(name_filters_match(u'concrete column', u'600 x 300', u'column', u'600'))
        self.assertFalse(name_filters_match(u'concrete column', u'600 x 300', u'column', u'900'))

    def test_empty_filters_match_everything(self):
        self.assertTrue(name_filters_match(u'', u'', u'', u''))


if __name__ == '__main__':
    unittest.main()
