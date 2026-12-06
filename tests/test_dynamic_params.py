# -*- coding: utf-8 -*-
"""Revit-free tests for the deterministic GUIDs and file path in nosa_utils.dynamic_params."""
import os
import re
import sys
import unittest
import uuid

_LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils import dynamic_params as dp  # noqa: E402

_V5 = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$')

_KEYS = [
    (u'PileMaster', u'NOSA_Coordinates', u'X coordinate'),
    (u'PileMaster', u'NOSA_Coordinates', u'Y coordinate'),
    (u'PileMaster', u'NOSA_Coordinates', u'Rotation angle'),
    (u'PileMaster', u'NOSA_Visibility', u'Show_in_Zone A'),
    (u'PileMaster', u'NOSA_Visibility', u'Show_in_Zona Señal'),
    (u'PileMaster', u'NOSA_Visibility', u'Show_in_区域'),
]


def _reference(scope, group, name):
    namespace = uuid.UUID(dp.NOSA_PARAM_NAMESPACE)
    key = u'{}/{}/{}'.format(scope, group, name)
    if sys.version_info[0] < 3:
        key = key.encode('utf-8')
    return str(uuid.uuid5(namespace, key))


class DeterministicGuidTests(unittest.TestCase):

    def test_same_input_same_guid(self):
        for key in _KEYS:
            self.assertEqual(dp.deterministic_guid(*key), dp.deterministic_guid(*key))

    def test_matches_python_uuid5(self):
        for key in _KEYS:
            self.assertEqual(dp.deterministic_guid(*key), _reference(*key))

    def test_well_formed_version_5(self):
        for key in _KEYS:
            self.assertTrue(_V5.match(dp.deterministic_guid(*key)), key)

    def test_scope_group_and_name_all_matter(self):
        base = dp.deterministic_guid(u'PileMaster', u'NOSA_Coordinates', u'X coordinate')
        self.assertNotEqual(base, dp.deterministic_guid(u'Other', u'NOSA_Coordinates', u'X coordinate'))
        self.assertNotEqual(base, dp.deterministic_guid(u'PileMaster', u'NOSA_Visibility', u'X coordinate'))
        self.assertNotEqual(base, dp.deterministic_guid(u'PileMaster', u'NOSA_Coordinates', u'Y coordinate'))

    def test_all_keys_distinct(self):
        guids = [dp.deterministic_guid(*key) for key in _KEYS]
        self.assertEqual(len(set(guids)), len(guids))

    def test_pinned_known_value(self):
        # changing it means every project's GUIDs change
        self.assertEqual(dp.deterministic_guid(u'PileMaster', u'NOSA_Coordinates', u'X coordinate'),
                         '75a57fc4-52a6-5ab0-983f-e4f2ae54acf4')

    def test_namespace_is_fixed(self):
        self.assertEqual(dp.NOSA_PARAM_NAMESPACE, '0ab74495-6c5b-4de5-a7cf-0b1ca05dfbdf')


class FilePathTests(unittest.TestCase):

    def test_dynamic_file_in_nosa_configs(self):
        path = dp.nosa_params_file_path().replace('\\', '/')
        self.assertTrue(path.endswith('NOSA_Configs/_shared_params_dynamic.txt'), path)


if __name__ == '__main__':
    unittest.main()
