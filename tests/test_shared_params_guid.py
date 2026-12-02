# -*- coding: utf-8 -*-
"""shared_params._find_parameter only builds a System.Guid for GUID-shaped text (C4)."""
import os
import sys
import types
import unittest

_LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils import shared_params  # noqa: E402

GUID = u'1fa47447-1b45-4516-8a07-a6590a69b83b'


class _Element(object):
    def __init__(self):
        self.by_guid, self.by_name = [], []

    def get_Parameter(self, guid):
        self.by_guid.append(guid)
        return None

    def LookupParameter(self, name):
        self.by_name.append(name)
        return u'param:' + name


class FindParameterTests(unittest.TestCase):

    def setUp(self):
        self.calls = []
        owner = self

        class _Guid(object):
            def __init__(self, text):
                owner.calls.append(text)
        fake = types.ModuleType('System')
        fake.Guid = _Guid
        self._saved = sys.modules.get('System')
        sys.modules['System'] = fake

    def tearDown(self):
        if self._saved is None:
            sys.modules.pop('System', None)
        else:
            sys.modules['System'] = self._saved

    def test_is_guid(self):
        self.assertTrue(shared_params.is_guid(GUID))
        self.assertTrue(shared_params.is_guid(u'{' + GUID.upper() + u'}'))
        for text in (u'Bar Mark', u'', None, GUID[:-1], GUID + u'0', u'zfa47447-1b45-4516-8a07-a6590a69b83b'):
            self.assertFalse(shared_params.is_guid(text), text)

    def test_a_name_never_reaches_system_guid(self):
        element = _Element()
        self.assertEqual(shared_params._find_parameter(element, u'Bar Mark'), u'param:Bar Mark')
        self.assertEqual(self.calls, [])
        self.assertEqual(element.by_guid, [])

    def test_a_guid_is_looked_up_by_guid_first(self):
        element = _Element()
        shared_params._find_parameter(element, GUID)
        self.assertEqual(self.calls, [GUID])
        self.assertEqual(len(element.by_guid), 1)
        self.assertEqual(element.by_name, [GUID])         # falls back to the name when no parameter has it


if __name__ == '__main__':
    unittest.main()
