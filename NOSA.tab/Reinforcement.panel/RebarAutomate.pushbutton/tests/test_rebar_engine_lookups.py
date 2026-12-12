# -*- coding: utf-8 -*-
"""nosa_bars_in_footprint and bottom_mat_top_z read only the bars they need (no Revit)."""
from __future__ import absolute_import, print_function, unicode_literals
import os
import sys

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


class _Pt(object):
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = x, y, z


class _Param(object):
    def __init__(self, value):
        self._v = value

    def AsString(self):
        return self._v


class _Curve(object):
    def __init__(self, z):
        self._z = z

    def Tessellate(self):
        return [_Pt(0.0, 0.0, self._z), _Pt(1.0, 0.0, self._z + 1.0)]


class _Bend(object):
    BarModelDiameter = 0.1


class _Rebar(object):
    def __init__(self, layer, box=None, z=0.0, host=None):
        self.layer, self.box, self.z, self.host = layer, box, z, host

    def LookupParameter(self, name):
        return None if self.layer is None else _Param(self.layer)

    def GetHostId(self):
        return self.host

    def GetTransformedCenterlineCurves(self, *args):
        return [_Curve(self.z)]

    def GetBendData(self):
        return _Bend()


class _Outline(object):
    def __init__(self, lo, hi):
        self.lo, self.hi = lo, hi


class _BoxFilter(object):
    def __init__(self, outline):
        self.outline = outline

    def passes(self, rebar):
        if rebar.box is None:
            return False
        (x0, y0), (x1, y1) = rebar.box
        return not (x1 < self.outline.lo.X or x0 > self.outline.hi.X or
                    y1 < self.outline.lo.Y or y0 > self.outline.hi.Y)


class _Collector(object):
    scans = 0

    def __init__(self, doc):
        self._items = list(doc.rebars)
        _Collector.scans += 1

    def OfClass(self, _cls):
        return self

    def WherePasses(self, flt):
        self._items = [r for r in self._items if flt.passes(r)]
        return self

    def __iter__(self):
        return iter(self._items)


class _Doc(object):
    def __init__(self, rebars):
        self.rebars = rebars


class _Host(object):
    Id = 'foundation'


class _HostData(object):
    def __init__(self, rebars):
        self._r = rebars

    def GetRebarsInHost(self):
        return self._r


class _Bbox(object):
    def __init__(self, x0, y0, x1, y1):
        self.Min, self.Max = _Pt(x0, y0, 0.0), _Pt(x1, y1, 10.0)


class _Element(object):
    def __init__(self, bbox):
        self._b = bbox

    def get_BoundingBox(self, _view):
        return self._b


def _patch(rebar_set_data=None, points=None, filter_fails=False):
    saved = (rebar_engine.DB, rebar_engine.DBS, rebar_engine.rebar_bar_plan_points)
    fake_db = type(str('DB'), (), {})()
    fake_db.FilteredElementCollector = _Collector
    fake_db.XYZ = _Pt
    fake_db.Outline = _Outline
    if filter_fails:
        def _boom(_outline):
            raise RuntimeError('no filter')
        fake_db.BoundingBoxIntersectsFilter = _boom
    else:
        fake_db.BoundingBoxIntersectsFilter = _BoxFilter
    fake_dbs = type(str('DBS'), (), {})()
    fake_dbs.Rebar = object
    fake_dbs.MultiplanarOption = type(str('M'), (), {'IncludeOnlyPlanarCurves': 0})
    fake_dbs.RebarHostData = type(str('H'), (), {
        'GetRebarHostData': staticmethod(lambda host: rebar_set_data)})
    rebar_engine.DB, rebar_engine.DBS = fake_db, fake_dbs
    if points is not None:
        rebar_engine.rebar_bar_plan_points = points
    return saved


def _restore(saved):
    rebar_engine.DB, rebar_engine.DBS, rebar_engine.rebar_bar_plan_points = saved


def test_footprint_only_reads_bars_whose_box_overlaps_it():
    near = _Rebar(u'dowel', box=((1.0, 1.0), (2.0, 2.0)))
    far = _Rebar(u'dowel', box=((50.0, 50.0), (51.0, 51.0)))
    read = []

    def _points(rebar):
        read.append(rebar)
        return [_Pt(1.5, 1.5, 0.0)]

    saved = _patch(points=_points)
    try:
        found = rebar_engine.nosa_bars_in_footprint(
            _Doc([near, far]), _Element(_Bbox(0.0, 0.0, 3.0, 3.0)), (u'dowel',))
    finally:
        _restore(saved)
    assert found == [near]
    assert read == [near], u'the far bar must not be tessellated'


def test_footprint_ignores_other_layers_and_unmarked_bars():
    other = _Rebar(u'bottom_x', box=((1.0, 1.0), (2.0, 2.0)))
    plain = _Rebar(None, box=((1.0, 1.0), (2.0, 2.0)))
    saved = _patch(points=lambda r: [_Pt(1.5, 1.5, 0.0)])
    try:
        found = rebar_engine.nosa_bars_in_footprint(
            _Doc([other, plain]), _Element(_Bbox(0.0, 0.0, 3.0, 3.0)), (u'dowel',))
    finally:
        _restore(saved)
    assert found == []


def test_footprint_falls_back_to_every_bar_when_the_filter_is_refused():
    near = _Rebar(u'dowel', box=((1.0, 1.0), (2.0, 2.0)))
    nobox = _Rebar(u'dowel', box=None)
    saved = _patch(points=lambda r: [_Pt(1.5, 1.5, 0.0)], filter_fails=True)
    try:
        found = rebar_engine.nosa_bars_in_footprint(
            _Doc([near, nobox]), _Element(_Bbox(0.0, 0.0, 3.0, 3.0)), (u'dowel',))
    finally:
        _restore(saved)
    assert found == [near, nobox]


def test_footprint_of_an_element_without_a_box_is_empty():
    saved = _patch(points=lambda r: [])
    try:
        assert rebar_engine.nosa_bars_in_footprint(_Doc([]), _Element(None), (u'dowel',)) == []
    finally:
        _restore(saved)


def test_bottom_mat_top_is_read_from_the_host_without_scanning_the_document():
    low = _Rebar(u'bottom_x', z=1.0)
    high = _Rebar(u'bottom_y', z=2.0)
    top_bar = _Rebar(u'top_x', z=9.0)
    _Collector.scans = 0
    saved = _patch(rebar_set_data=_HostData([low, high, top_bar]))
    try:
        top = rebar_engine.bottom_mat_top_z(_Doc([]), _Host())
    finally:
        _restore(saved)
    assert abs(top - (2.0 + 0.05)) < 1e-9
    assert _Collector.scans == 0


def test_bottom_mat_top_falls_back_to_the_document_scan_without_host_data():
    mine = _Rebar(u'bottom_x', z=3.0, host='foundation')
    stranger = _Rebar(u'bottom_x', z=7.0, host='other')
    saved = _patch(rebar_set_data=None)
    try:
        top = rebar_engine.bottom_mat_top_z(_Doc([mine, stranger]), _Host())
    finally:
        _restore(saved)
    assert abs(top - 3.05) < 1e-9


def test_bottom_mat_top_is_none_when_the_host_has_no_mat():
    saved = _patch(rebar_set_data=_HostData([_Rebar(u'top_x', z=1.0)]))
    try:
        assert rebar_engine.bottom_mat_top_z(_Doc([]), _Host()) is None
    finally:
        _restore(saved)
