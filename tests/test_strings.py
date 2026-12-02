# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'lib'))
from nosa_utils import strings


class StringsTests(unittest.TestCase):
    def test_formats_arguments(self):
        self.assertEqual(strings.t(u'result.summary', 3, 2, 1), u'Created: 3\nSkipped: 2\nFailed:  1')

    def test_unknown_key_returns_the_key(self):
        self.assertEqual(strings.t(u'no.such.key'), u'no.such.key')

    def test_unknown_locale_is_ignored(self):
        strings.set_locale(u'xx-XX')
        self.assertEqual(strings.t(u'button.cancel'), u'Cancel')

    def test_missing_key_in_other_locale_falls_back_to_british_english(self):
        strings.CATALOGUE[u'test-XX'] = {}
        strings.set_locale(u'test-XX')
        try:
            self.assertEqual(strings.t(u'button.close'), u'Close')
        finally:
            strings.set_locale(strings.DEFAULT_LOCALE)
            del strings.CATALOGUE[u'test-XX']

    def test_no_american_spellings(self):
        words = (u'color', u'initialize', u'canceled', u'center')
        for text in strings.CATALOGUE[strings.DEFAULT_LOCALE].values():
            for word in words:
                self.assertNotIn(word, text.lower())


if __name__ == '__main__':
    unittest.main()
