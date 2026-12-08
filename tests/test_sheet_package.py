# -*- coding: utf-8 -*-
"""rebar_views — the package a RebarAutomate sheet is filed in, and the message when it is not (Block 23)."""
from __future__ import absolute_import, division, print_function, unicode_literals
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'NOSA.tab', 'Reinforcement.panel',
                                'RebarAutomate.pushbutton', 'lib'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'lib'))
import rebar_views as rv  # noqa: E402

RC_SCHEDULES = u"5500's - RC schedules"


class _Param(object):
    def __init__(self, value, read_only=False):
        self.value = value
        self.IsReadOnly = read_only

    def AsString(self):
        return self.value


class _Sheet(object):
    def __init__(self, number, params):
        self.SheetNumber = number
        self.params = params

    def LookupParameter(self, name):
        return self.params.get(name)


class SheetPackageTests(unittest.TestCase):
    def test_bar_schedule_numbers_go_to_rc_schedules(self):
        for number in (u'5500', u'5512', u'5999'):
            self.assertEqual(rv.sheet_package(number), RC_SCHEDULES)

    def test_rc_detail_numbers_go_to_rc_details(self):
        self.assertEqual(rv.sheet_package(u'4503'), u"4500's - RC details")

    def test_empty_number_falls_back(self):
        self.assertEqual(rv.sheet_package(u''), rv.RC_PACKAGE)

    def test_full_nosa_string_uses_its_last_four_digits(self):
        self.assertEqual(rv.sheet_package(u'P1234-NOSA-XX-ZZ-SH-S-5501'), RC_SCHEDULES)


class PackageProblemTests(unittest.TestCase):
    def test_filed_sheet_has_no_problem(self):
        sheet = _Sheet(u'5501', {u'Package': _Param(RC_SCHEDULES)})
        self.assertIsNone(rv.package_problem(sheet, RC_SCHEDULES))

    def test_missing_parameter_is_reported(self):
        message = rv.package_problem(_Sheet(u'5501', {}), RC_SCHEDULES)
        self.assertIsNotNone(message)
        self.assertIn(u'Package', message)
        self.assertIn(u'5501', message)

    def test_read_only_parameter_is_reported(self):
        sheet = _Sheet(u'5501', {u'Package': _Param(u'', read_only=True)})
        self.assertIn(u"no writable 'Package'", rv.package_problem(sheet, RC_SCHEDULES))

    def test_different_value_is_reported(self):
        sheet = _Sheet(u'5501', {u'Package': _Param(u"4500's - RC details")})
        message = rv.package_problem(sheet, RC_SCHEDULES)
        self.assertIsNotNone(message)
        self.assertIn(RC_SCHEDULES, message)


class PackageProblemReportTests(unittest.TestCase):
    def setUp(self):
        del rv.PACKAGE_PROBLEMS[:]

    def test_problems_since_start_go_to_the_report_once(self):
        rv.PACKAGE_PROBLEMS.append(u'earlier run')
        start = len(rv.PACKAGE_PROBLEMS)
        rv.PACKAGE_PROBLEMS.extend([u'Sheet 4503: x', u'Sheet 4503: x', u'Sheet 4504: y'])
        report = {'errors': [u'Sheet 4504: y']}
        rv._report_package_problems(start, report)
        self.assertEqual(report['errors'], [u'Sheet 4504: y', u'Sheet 4503: x'])
        self.assertEqual(rv.PACKAGE_PROBLEMS, [u'earlier run'])

    def test_placer_reports_even_when_it_raises(self):
        original = rv._sheet_views_placed

        def failing(*args):
            rv.PACKAGE_PROBLEMS.append(u'Sheet 4505: z')
            raise RuntimeError('boom')
        rv._sheet_views_placed = failing
        report = {'errors': []}
        try:
            with self.assertRaises(RuntimeError):
                rv._sheet_views(None, [], [], None, [], None, False, None, [], None, 'beam', u'B1', report)
        finally:
            rv._sheet_views_placed = original
        self.assertEqual(report['errors'], [u'Sheet 4505: z'])


if __name__ == '__main__':
    unittest.main()
