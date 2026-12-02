# -*- coding: utf-8 -*-
"""Every Revit API name the extension uses exists in Revit 2024-2027 (or is marked or listed)."""
import os
import sys

_TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import check_api_names as checker  # noqa: E402


def test_no_unknown_api_names():
    new, stale = checker.split_pending(checker.scan(), checker._read_list(checker.PENDING))
    report = [u'{}:{} {} ({})'.format(rel, line, name, checker.years(mask)) for rel, line, name, mask in new]
    assert not report, u'\n'.join(report)
    assert not stale, u'pending.txt entries no longer needed: {}'.format(stale)
