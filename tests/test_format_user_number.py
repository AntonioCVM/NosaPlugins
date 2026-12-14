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



class ParseUserNumberTests(unittest.TestCase):
    def test_plain_and_decimal_comma(self):
        from nosa_utils.number_format import parse_user_number
        self.assertEqual(parse_user_number(u'300'), 300.0)
        self.assertEqual(parse_user_number(u'12,5'), 12.5)
        self.assertEqual(parse_user_number(u'-0.25'), -0.25)

    def test_trailing_unit_is_ignored(self):
        from nosa_utils.number_format import parse_user_number
        self.assertEqual(parse_user_number(u'300 mm'), 300.0)
        self.assertEqual(parse_user_number(u'12,5 m\u00b2'), 12.5)
        self.assertEqual(parse_user_number(u'45\u00b0'), 45.0)

    def test_thousands_separators(self):
        from nosa_utils.number_format import parse_user_number
        self.assertEqual(parse_user_number(u'1,234.5'), 1234.5)
        self.assertEqual(parse_user_number(u'1.234,5'), 1234.5)
        self.assertEqual(parse_user_number(u'1,234,567'), 1234567.0)

    def test_not_a_number(self):
        from nosa_utils.number_format import parse_user_number
        for text in (u'', u'abc', u'mm 300', None):
            self.assertIsNone(parse_user_number(text), text)


class ParseIntTextTests(unittest.TestCase):
    def test_words_and_numbers(self):
        from nosa_utils.number_format import parse_int_text
        self.assertEqual(parse_int_text(u'Yes'), 1)
        self.assertEqual(parse_int_text(u'no'), 0)
        self.assertEqual(parse_int_text(u'7'), 7)
        self.assertEqual(parse_int_text(u' 3.0 '), 3)

    def test_fraction_is_refused(self):
        from nosa_utils.number_format import parse_int_text
        self.assertIsNone(parse_int_text(u'1.5'))
        self.assertIsNone(parse_int_text(u'maybe'))


if __name__ == '__main__':
    unittest.main()
