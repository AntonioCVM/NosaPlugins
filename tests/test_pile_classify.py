# -*- coding: utf-8 -*-
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB = os.path.join(ROOT, 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils.pile_classify import is_pile_name, is_pilecap_name  # noqa: E402


class ClassifyTests(unittest.TestCase):
    def test_caps(self):
        for n in (u'Pile Cap 4P', u'Encepado 2P', u'ENC-1', u'Zapata aislada', u'Raft', u'Pilecap'):
            self.assertTrue(is_pilecap_name(n), n)

    def test_enc_is_a_whole_word(self):
        for n in (u'Reference Level Beam', u'Fence post', u'Concrete column', u'Presence'):
            self.assertFalse(is_pilecap_name(n), n)

    def test_piles(self):
        for n in (u'Pile 600', u'Pilote CPI-8', u'Micropilote', u'Piling'):
            self.assertTrue(is_pile_name(n), n)

    def test_cap_is_not_a_pile(self):
        for n in (u'Pile Cap', u'Encepado de pilotes', u'Pilecap 3P'):
            self.assertFalse(is_pile_name(n), n)

    def test_pile_foundation_stays_a_pile(self):
        self.assertTrue(is_pile_name(u'Pile Foundation - Bored'))

    def test_empty(self):
        self.assertFalse(is_pile_name(None))
        self.assertFalse(is_pilecap_name(u''))


if __name__ == '__main__':
    unittest.main()
