# -*- coding: utf-8 -*-
from __future__ import absolute_import, print_function, unicode_literals
import os
import sys
import unittest

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import run_report  # noqa: E402

LOG = u'\n'.join([
    u'2 footing(s), 0 floor(s) processed.',
    u'14 Rebar element(s) created (sets count as one each).',
    u'',
    u'4 issue(s):',
    u'Footing 1521840: no RebarBarType found for 18mm.',
    u'Footing 1521841: no RebarBarType found for 18mm.',
    u'Footing 1521840: side rebar — 12 mm short of the face.',
    u'Cancelled: 1 of 2 footing done.'])


class RunReportTests(unittest.TestCase):
    def test_summary_is_what_comes_before_the_issues(self):
        report = run_report.group_log(LOG)
        self.assertEqual(report['summary'], [u'2 footing(s), 0 floor(s) processed.',
                                             u'14 Rebar element(s) created (sets count as one each).'])

    def test_equal_messages_group_with_all_their_elements(self):
        groups = run_report.group_log(LOG)['groups']
        first = groups[0]
        self.assertEqual((first['count'], first['ids']), (2, [1521840, 1521841]))
        self.assertEqual(len(groups), 3)

    def test_markdown_links_every_element_and_counts(self):
        text = run_report.markdown(run_report.group_log(LOG), lambda i: u'[%d]' % i)
        self.assertIn(u'| no RebarBarType found for 18mm. | 2 | [1521840] [1521841] |', text)
        self.assertIn(u'4 issue(s), 3 kind(s)', text)

    def test_a_log_without_issues_says_so(self):
        text = run_report.markdown(run_report.group_log(u'3 column(s) processed.'), str)
        self.assertIn(u'No issues reported.', text)

    def test_long_element_lists_are_cut(self):
        log = u'1 done.\n\n40 issue(s):\n' + u'\n'.join(u'Wall %d: cut short.' % (100000 + i) for i in range(40))
        text = run_report.markdown(run_report.group_log(log), lambda i: u'x')
        self.assertIn(u'… and 10 more', text)

    def test_named_elements_still_group_by_message(self):
        log = u"1 done.\n\n2 issue(s):\nFooting 'F1' 123456: cut short.\nFooting F-12 123457: cut short."
        groups = run_report.group_log(log)['groups']
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]['ids'], [123456, 123457])

    def test_empty_log(self):
        self.assertEqual(run_report.group_log(u''), {'summary': [], 'groups': []})


if __name__ == '__main__':
    unittest.main()
