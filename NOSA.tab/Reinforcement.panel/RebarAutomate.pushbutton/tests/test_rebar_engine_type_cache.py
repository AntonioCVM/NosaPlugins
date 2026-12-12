# -*- coding: utf-8 -*-
"""Bar type, hook type and shape lookups scan the document once (no Revit)."""
from __future__ import absolute_import, print_function, unicode_literals
import math
import os
import sys
import unittest

_EXT_LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', 'lib'))
if _EXT_LIB not in sys.path:
    sys.path.insert(0, _EXT_LIB)
from tests_support import revit_stubs  # noqa: E402

if 'Autodesk' not in sys.modules:
    revit_stubs.install_revit_stubs(db_attrs={}, structure_attrs={})
revit_stubs.install_system_stubs(full_tree=True, only_if_missing=True)

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import rebar_engine  # noqa: E402

_MM = rebar_engine._MM_PER_FT


class _Kind(object):
    pass


class _BarType(object):
    def __init__(self, dia_mm):
        self.BarDiameter = dia_mm / _MM
        self.IsValidObject = True


class _Hook(object):
    def __init__(self, deg, style):
        self.HookAngle = math.radians(deg)
        self.Style = style
        self.IsValidObject = True


class _Shape(object):
    def __init__(self, name):
        self.name = name
        self.IsValidObject = True


class _Collector(object):
    elements = {}
    to_elements_calls = 0

    def __init__(self, doc):
        self._kind = None

    def OfClass(self, cls):
        self._kind = cls
        return self

    def GetElementCount(self):
        return len(_Collector.elements[self._kind])

    def ToElements(self):
        _Collector.to_elements_calls += 1
        return list(_Collector.elements[self._kind])

    def __iter__(self):
        _Collector.to_elements_calls += 1
        return iter(_Collector.elements[self._kind])


class _NameValue(object):
    @staticmethod
    def GetValue(shape):
        return shape.name


class _Style(object):
    Standard = 'standard'
    StirrupTie = 'stirrup'


class TypeCacheTests(unittest.TestCase):
    def setUp(self):
        self._saved = (rebar_engine.DB, rebar_engine.DBS)
        self.bar_cls, self.hook_cls, self.shape_cls = _Kind(), _Kind(), _Kind()
        fake_db = type(str('DB'), (), {})()
        fake_db.FilteredElementCollector = _Collector
        fake_db.Element = type(str('Element'), (), {'Name': _NameValue})
        fake_dbs = type(str('DBS'), (), {})()
        fake_dbs.RebarBarType, fake_dbs.RebarHookType = self.bar_cls, self.hook_cls
        fake_dbs.RebarShape = self.shape_cls
        fake_dbs.RebarStyle = _Style
        rebar_engine.DB, rebar_engine.DBS = fake_db, fake_dbs
        self.bars = [_BarType(10), _BarType(16), _BarType(20)]
        self.hooks = [_Hook(90, 'standard'), _Hook(135, 'stirrup')]
        self.shapes = [_Shape('26'), _Shape('75')]
        _Collector.elements = {self.bar_cls: self.bars, self.hook_cls: self.hooks, self.shape_cls: self.shapes}
        _Collector.to_elements_calls = 0
        rebar_engine.clear_type_caches()
        self.doc = object()

    def tearDown(self):
        rebar_engine.DB, rebar_engine.DBS = self._saved
        rebar_engine.clear_type_caches()

    def test_bar_type_found_and_read_once(self):
        self.assertIs(rebar_engine.get_bar_type_by_diameter(self.doc, 16), self.bars[1])
        self.assertIs(rebar_engine.get_bar_type_by_diameter(self.doc, 20), self.bars[2])
        self.assertIsNone(rebar_engine.get_bar_type_by_diameter(self.doc, 32))
        self.assertEqual(_Collector.to_elements_calls, 1)

    def test_new_type_is_seen_without_clearing(self):
        self.assertIsNone(rebar_engine.get_bar_type_by_diameter(self.doc, 25))
        added = _BarType(25)
        self.bars.append(added)
        self.assertIs(rebar_engine.get_bar_type_by_diameter(self.doc, 25), added)

    def test_deleted_type_is_dropped(self):
        rebar_engine.get_bar_type_by_diameter(self.doc, 16)
        self.bars[1].IsValidObject = False
        self.bars[1] = _BarType(16)
        self.assertIs(rebar_engine.get_bar_type_by_diameter(self.doc, 16), self.bars[1])

    def test_other_document_has_its_own_rows(self):
        other = object()
        rebar_engine.get_bar_type_by_diameter(self.doc, 16)
        rebar_engine.get_bar_type_by_diameter(other, 16)
        self.assertEqual(_Collector.to_elements_calls, 2)

    def test_clear_forces_a_rescan(self):
        rebar_engine.get_bar_type_by_diameter(self.doc, 16)
        rebar_engine.clear_type_caches()
        rebar_engine.get_bar_type_by_diameter(self.doc, 16)
        self.assertEqual(_Collector.to_elements_calls, 2)

    def test_hooks_by_angle_and_style(self):
        self.assertIs(rebar_engine.get_hook_type_by_angle(self.doc, 90), self.hooks[0])
        self.assertIsNone(rebar_engine.get_hook_type_by_angle(self.doc, 135))
        self.assertIs(rebar_engine.get_link_hook_type(self.doc, 135), self.hooks[1])
        self.assertEqual(_Collector.to_elements_calls, 1)

    def test_shapes_by_name(self):
        self.assertIs(rebar_engine.find_rebar_shape(self.doc, '26'), self.shapes[0])
        self.assertIsNone(rebar_engine.find_rebar_shape(self.doc, '99'))
        self.assertIs(rebar_engine.get_rebar_shape_by_name(self.doc, ' 75 '), self.shapes[1])
        self.assertEqual(_Collector.to_elements_calls, 1)

    def test_renaming_a_shape_refreshes_the_names(self):
        self.assertIsNone(rebar_engine.find_rebar_shape(self.doc, 'U1'))
        self.shapes[0].name = 'U1'
        rebar_engine._TYPE_CACHE.pop(('shape', id(self.doc)), None)
        self.assertIs(rebar_engine.find_rebar_shape(self.doc, 'U1'), self.shapes[0])


if __name__ == '__main__':
    unittest.main()
