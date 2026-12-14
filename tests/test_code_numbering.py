# -*- coding: utf-8 -*-
import os
import sys
import unittest

_LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils.code_numbering import assign_sequential_codes  # noqa: E402


class AssignSequentialCodesTests(unittest.TestCase):
    def test_plain_numbering_per_prefix(self):
        items = [('a', u'C', u'', u''), ('b', u'C', u'', u''), ('c', u'B', u'', u'')]
        self.assertEqual(assign_sequential_codes(items), {'a': u'C1', 'b': u'C2', 'c': u'B1'})

    def test_only_empty_continues_after_the_existing_codes(self):
        items = [('a', u'C', u'', u'C1'), ('b', u'C', u'', u'C2'), ('c', u'C', u'', u'')]
        out = assign_sequential_codes(items, only_empty=True)
        self.assertEqual(out['a'], u'C1')
        self.assertEqual(out['b'], u'C2')
        self.assertEqual(out['c'], u'C3')

    def test_only_empty_never_repeats_a_kept_code(self):
        items = [('new', u'C', u'', u''), ('old', u'C', u'', u'C1')]
        out = assign_sequential_codes(items, only_empty=True)
        self.assertEqual(out['old'], u'C1')
        self.assertEqual(out['new'], u'C2')
        self.assertEqual(len(set(out.values())), 2)

    def test_gap_in_existing_numbers_is_not_filled(self):
        items = [('a', u'C', u'', u'C7'), ('b', u'C', u'', u'')]
        self.assertEqual(assign_sequential_codes(items, only_empty=True)['b'], u'C8')

    def test_suffix_is_respected(self):
        items = [('a', u'C', u'-X', u'C2-X'), ('b', u'C', u'-X', u'')]
        self.assertEqual(assign_sequential_codes(items, only_empty=True)['b'], u'C3-X')

    def test_without_only_empty_existing_codes_are_replaced(self):
        items = [('a', u'C', u'', u'C9'), ('b', u'C', u'', u'')]
        self.assertEqual(assign_sequential_codes(items), {'a': u'C1', 'b': u'C2'})



class CodeShapeTests(unittest.TestCase):
    def test_numbering_codes_are_recognised(self):
        from nosa_utils.code_numbering import looks_like_numbering
        for code in (u'', u'P-12', u'PC03', u'C4-X', u'  P-01  '):
            self.assertTrue(looks_like_numbering(code), code)

    def test_free_text_is_not_a_code(self):
        from nosa_utils.code_numbering import looks_like_numbering
        for text in (u'Check rebar before pour', u'See drawing 4', u'Pile 5 needs redesign'):
            self.assertFalse(looks_like_numbering(text), text)

    def test_longer_and_dotted_codes(self):
        from nosa_utils.code_numbering import looks_like_numbering
        for code in (u'PILECAP-01', u'PC-A-01', u'P.01', u'PC-01-ABCDE'):
            self.assertTrue(looks_like_numbering(code), code)

    def test_configured_prefix_and_suffix_are_recognised(self):
        from nosa_utils.code_numbering import looks_like_numbering
        self.assertTrue(looks_like_numbering(u'1P/07 (A)', [(u'1P/', u' (A)')]))
        self.assertFalse(looks_like_numbering(u'1P/07 (A)', [(u'PC-', u'')]))

    def test_short_free_text_with_a_number_is_kept(self):
        from nosa_utils.code_numbering import looks_like_numbering
        for text in (u'Pile 5 fix', u'check level 3 ok'):
            self.assertFalse(looks_like_numbering(text), text)

    def test_highest_number_by_prefix(self):
        from nosa_utils.code_numbering import highest_number
        self.assertEqual(highest_number([u'PC-01', u'PC-07', u'P-09', u''], u'PC-'), 7)
        self.assertEqual(highest_number([u'C2-X', u'C5-X', u'C9'], u'C', u'-X'), 5)
        self.assertEqual(highest_number([], u'PC-'), 0)


if __name__ == '__main__':
    unittest.main()
