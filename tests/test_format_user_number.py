# -*- coding: utf-8 -*-
import os
import sys
import unittest

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils.number_format import format_user_number  # noqa: E402


class FormatUserNumberTests(unittest.TestCase):
    def test_no_exponent_and_no_trailing_zeros(self):
        self.assertEqual(format_user_number(300.0), u'300')
        self.assertEqual(format_user_number(0.00002), u'0.00002')
        self.assertEqual(format_user_number(12.5), u'12.5')

    def test_zero_and_negative(self):
        self.assertEqual(format_user_number(0.0), u'0')
        self.assertEqual(format_user_number(-0.0000001), u'0')
        self.assertEqual(format_user_number(-45.25), u'-45.25')

    def test_large_value_stays_plain(self):
        self.assertEqual(format_user_number(1234567.0), u'1234567')


if __name__ == '__main__':
    unittest.main()
