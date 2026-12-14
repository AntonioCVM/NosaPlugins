# -*- coding: utf-8 -*-
import os
import sys
import unittest

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils.quantity_rules import steel_name_hint  # noqa: E402


class SteelNameHintTests(unittest.TestCase):
    def test_plain_words(self):
        for name in (u'Structural Steel', u'Acero A42', u'steel S355'):
            self.assertTrue(steel_name_hint(name), name)

    def test_grades_and_sections(self):
        for name in (u'S355JR', u'S275', u'HEB200', u'IPE 300', u'CHS 168.3x6', u'UC 254x254', u'RHS100'):
            self.assertTrue(steel_name_hint(name), name)

    def test_concrete_and_lookalikes_are_not_steel(self):
        for name in (u'Concrete C30/37', u'Hormigon HA-30', u'Pipe insulation', u'Heavy ahead', u'Ubuntu', u'', None):
            self.assertFalse(steel_name_hint(name), name)


if __name__ == '__main__':
    unittest.main()
