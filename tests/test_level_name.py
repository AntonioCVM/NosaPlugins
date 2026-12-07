# -*- coding: utf-8 -*-
"""Revit-free tests for nosa_utils.revit_helpers.level_name."""
import os
import sys
import types
import unittest
from unittest import mock

_LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils.revit_helpers import level_name  # noqa: E402

_MODULES = ('Autodesk', 'Autodesk.Revit', 'Autodesk.Revit.DB')


class _Id(object):
    def __init__(self, value):
        self.Value = value


class _Param(object):
    def __init__(self, level_id, has_value=True):
        self._id = level_id
        self.HasValue = has_value

    def AsElementId(self):
        return self._id


class _Level(object):
    def __init__(self, name):
        self.Name = name


class _Doc(object):
    def __init__(self, levels):
        self._levels = levels

    def GetElement(self, eid):
        return self._levels.get(eid.Value)


class _El(object):
    def __init__(self, params=None, level_id=None, raises=()):
        self._params = params or {}
        self._level_id = level_id
        self._raises = raises

    @property
    def LevelId(self):
        if self._level_id is None:
            raise AttributeError('LevelId')
        return self._level_id

    def get_Parameter(self, bip):
        if bip in self._raises:
            raise ValueError(bip)
        return self._params.get(bip)


def _stub_revit():
    db = types.ModuleType('Autodesk.Revit.DB')
    db.BuiltInParameter = types.SimpleNamespace(
        FAMILY_LEVEL_PARAM='FAMILY_LEVEL_PARAM', LEVEL_PARAM='LEVEL_PARAM',
        SCHEDULE_LEVEL_PARAM='SCHEDULE_LEVEL_PARAM',
        INSTANCE_REFERENCE_LEVEL_PARAM='INSTANCE_REFERENCE_LEVEL_PARAM')
    revit = types.ModuleType('Autodesk.Revit')
    revit.DB = db
    root = types.ModuleType('Autodesk')
    root.Revit = revit
    return {'Autodesk': root, 'Autodesk.Revit': revit, 'Autodesk.Revit.DB': db}


class LevelNameTests(unittest.TestCase):

    def setUp(self):
        self._saved = dict((k, sys.modules.get(k)) for k in _MODULES)
        sys.modules.update(_stub_revit())
        self.doc = _Doc({10: _Level(u'Level 1'), 20: _Level(u'Level 2')})
        patcher = mock.patch('nosa_utils.revit_helpers.log_swallowed')
        self.log = patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        for key, mod in self._saved.items():
            if mod is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = mod

    def test_first_matching_bip_wins(self):
        el = _El({'LEVEL_PARAM': _Param(_Id(20)), 'SCHEDULE_LEVEL_PARAM': _Param(_Id(10))})
        self.assertEqual(level_name(self.doc, el, ('FAMILY_LEVEL_PARAM', 'LEVEL_PARAM',
                                                   'SCHEDULE_LEVEL_PARAM')), u'Level 2')

    def test_param_without_value_is_skipped(self):
        el = _El({'FAMILY_LEVEL_PARAM': _Param(_Id(20), has_value=False),
                  'LEVEL_PARAM': _Param(_Id(10))})
        self.assertEqual(level_name(self.doc, el, ('FAMILY_LEVEL_PARAM', 'LEVEL_PARAM')), u'Level 1')

    def test_unresolved_level_falls_through_to_default(self):
        el = _El({'FAMILY_LEVEL_PARAM': _Param(_Id(-1))})
        self.assertEqual(level_name(self.doc, el, ('FAMILY_LEVEL_PARAM',), default=u'—'), u'—')

    def test_raising_bip_does_not_stop_the_next(self):
        el = _El({'LEVEL_PARAM': _Param(_Id(10))}, raises=('FAMILY_LEVEL_PARAM',))
        self.assertEqual(level_name(self.doc, el, ('FAMILY_LEVEL_PARAM', 'LEVEL_PARAM'),
                                    log_key=u'test', log_where=u'_level_name'), u'Level 1')
        self.log.assert_called_once_with(u'test', u'_level_name')

    def test_unknown_bip_name_is_skipped(self):
        el = _El({'LEVEL_PARAM': _Param(_Id(10))})
        self.assertEqual(level_name(self.doc, el, ('NOT_A_BIP', 'LEVEL_PARAM')), u'Level 1')

    def test_non_string_bip_used_as_is(self):
        bip = object()
        el = _El({bip: _Param(_Id(20))})
        self.assertEqual(level_name(self.doc, el, (bip,)), u'Level 2')

    def test_level_id_tried_before_bips(self):
        el = _El({'FAMILY_LEVEL_PARAM': _Param(_Id(20))}, level_id=_Id(10))
        self.assertEqual(level_name(self.doc, el, ('FAMILY_LEVEL_PARAM',), use_level_id=True),
                         u'Level 1')

    def test_invalid_level_id_falls_back_to_bips(self):
        el = _El({'FAMILY_LEVEL_PARAM': _Param(_Id(20))}, level_id=_Id(-1))
        self.assertEqual(level_name(self.doc, el, ('FAMILY_LEVEL_PARAM',), use_level_id=True),
                         u'Level 2')

    def test_falls_through_to_the_last_bip(self):
        el = _El({'FAMILY_LEVEL_PARAM': _Param(_Id(-1)),
                  'LEVEL_PARAM': _Param(_Id(10), has_value=False),
                  'INSTANCE_REFERENCE_LEVEL_PARAM': _Param(_Id(20))}, level_id=_Id(-1))
        self.assertEqual(level_name(self.doc, el, ('FAMILY_LEVEL_PARAM', 'LEVEL_PARAM',
                                                   'INSTANCE_REFERENCE_LEVEL_PARAM'),
                                    use_level_id=True, default=u'—'), u'Level 2')

    def test_missing_level_id_returns_default(self):
        self.assertEqual(level_name(self.doc, _El(), use_level_id=True, default='No Level'),
                         'No Level')

    def test_level_id_ignored_unless_requested(self):
        self.assertEqual(level_name(self.doc, _El(level_id=_Id(10))), u'')

    def test_element_name_option(self):
        el = _El({'LEVEL_PARAM': _Param(_Id(10))})
        self.assertEqual(level_name(self.doc, el, ('LEVEL_PARAM',), use_element_name=True),
                         u'Level 1')


if __name__ == '__main__':
    unittest.main()
