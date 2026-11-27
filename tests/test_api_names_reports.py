# -*- coding: utf-8 -*-
"""Reports that came out empty because they asked the API for names that do not exist (B1-B5)."""
import os
import sys

import pytest

_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(_ROOT, 'lib'))
_SCHEDULE_LIB = os.path.join(_ROOT, 'NOSA.tab', 'Structures.panel', 'Quantities.pulldown',
                             'StructuralSchedulePro.pushbutton', 'lib')
_QA_LIB = os.path.join(_ROOT, 'NOSA.tab', 'Structures.panel', 'QAHub.pushbutton', 'lib')
_HUB_LIB = os.path.join(_ROOT, 'NOSA.tab', 'Reinforcement.panel', 'RebarAutomate.pushbutton', 'lib', 'rebar_hub')

from tests_support import revit_stubs  # noqa: E402
from tests_support.revit_stubs import Namespace  # noqa: E402

with revit_stubs.permissive_imports():
    schedule_pro = revit_stubs.load_module('names_schedule_pro', os.path.join(_SCHEDULE_LIB, 'logic_schedule_pro.py'))
    bom = revit_stubs.load_module('names_bom', os.path.join(_SCHEDULE_LIB, 'logic_structural_bom.py'))
    cover = revit_stubs.load_module('names_cover', os.path.join(_QA_LIB, 'model_health', 'logic_cover_compliance.py'))
    impact = revit_stubs.load_module('names_impact', os.path.join(_QA_LIB, 'structural_qa', 'logic_schedule_impact.py'))
    auditor = revit_stubs.load_module('names_auditor', os.path.join(_HUB_LIB, 'logic_rebar_auditor.py'))

from nosa_utils.rebar_read import host_cover_mm  # noqa: E402
from nosa_utils.revit_helpers import level_id_of  # noqa: E402

MM = 1.0 / 304.8


def _bips(*names):
    """A BuiltInParameter enum holding only these names, so any other raises like Revit does."""
    return Namespace(**dict((name, name) for name in names))


_LEVEL_BIPS = ('FAMILY_BASE_LEVEL_PARAM', 'FAMILY_LEVEL_PARAM', 'INSTANCE_REFERENCE_LEVEL_PARAM',
               'LEVEL_PARAM', 'WALL_BASE_CONSTRAINT', 'SCHEDULE_LEVEL_PARAM')
_COVER_BIPS = ('CLEAR_COVER_TOP', 'CLEAR_COVER_BOTTOM', 'CLEAR_COVER_EXTERIOR', 'CLEAR_COVER_INTERIOR',
               'CLEAR_COVER_OTHER')


def _id(value):
    return Namespace(Value=value)


class _Param(object):
    HasValue = True

    def __init__(self, value):
        self.value = value

    def AsElementId(self):
        return self.value

    def AsDouble(self):
        return self.value

    def AsString(self):
        return self.value


class _Element(object):
    def __init__(self, number, params=None, **attrs):
        self.Id = _id(number)
        self.params = params or {}
        self.__dict__.update(attrs)

    def get_Parameter(self, bip):
        return self.params.get(bip)

    def LookupParameter(self, name):
        return None


class _Doc(object):
    def __init__(self, *elements):
        self.elements = dict((e.Id.Value, e) for e in elements)

    def GetElement(self, element_id):
        return self.elements.get(element_id.Value)


def _install(monkeypatch, **db_attrs):
    """Revit as IronPython sees it: DB has no Structure attribute until the namespace is imported."""
    db = revit_stubs.stub_module('Autodesk.Revit.DB', db_attrs)
    structure = revit_stubs.stub_module('Autodesk.Revit.DB.Structure', {'Rebar': 'Rebar'})
    monkeypatch.setitem(sys.modules, 'Autodesk', revit_stubs.stub_module('Autodesk'))
    monkeypatch.setitem(sys.modules, 'Autodesk.Revit', revit_stubs.stub_module('Autodesk.Revit', {'DB': db}))
    monkeypatch.setitem(sys.modules, 'Autodesk.Revit.DB', db)
    monkeypatch.setitem(sys.modules, 'Autodesk.Revit.DB.Structure', structure)
    return db


class _Collector(object):
    def __init__(self, elements):
        self.elements = elements

    def OfClass(self, cls):
        return _Collector(self.elements.get(cls, []) if isinstance(self.elements, dict) else self.elements)

    def OfCategory(self, category):
        return _Collector(self.elements.get(category, []))

    def WhereElementIsNotElementType(self):
        return self

    def ToElements(self):
        return list(self.elements)

    def __iter__(self):
        return iter(self.elements)


def _cover_type(number, mm):
    return _Element(number, CoverDistance=mm * MM)


@pytest.mark.parametrize('bip', _LEVEL_BIPS)
def test_level_id_of_reads_every_level_parameter(monkeypatch, bip):
    _install(monkeypatch, BuiltInParameter=_bips(*_LEVEL_BIPS))
    element = _Element(1, {bip: _Param(_id(7))})
    assert level_id_of(element).Value == 7


def test_level_id_of_ignores_unset_levels(monkeypatch):
    _install(monkeypatch, BuiltInParameter=_bips(*_LEVEL_BIPS))
    assert level_id_of(_Element(1, {'LEVEL_PARAM': _Param(_id(-1))})) is None


def test_host_cover_is_the_smallest_face_cover(monkeypatch):
    _install(monkeypatch, BuiltInParameter=_bips(*_COVER_BIPS))
    host = _Element(1, {'CLEAR_COVER_TOP': _Param(_id(10)), 'CLEAR_COVER_BOTTOM': _Param(_id(11))})
    doc = _Doc(_cover_type(10, 50), _cover_type(11, 40))
    assert round(host_cover_mm(doc, host), 6) == 40
    assert host_cover_mm(doc, _Element(2)) is None


def test_schedule_pro_returns_a_row_per_element(monkeypatch):
    names = _LEVEL_BIPS + ('ALL_MODEL_MARK', 'CURVE_ELEM_LENGTH', 'INSTANCE_LENGTH_PARAM', 'STRUCTURAL_MATERIAL_PARAM')
    category = Namespace(Name=u'Structural Columns')
    column = _Element(1, {'ALL_MODEL_MARK': _Param(u'C1'), 'FAMILY_BASE_LEVEL_PARAM': _Param(_id(7))},
                      Name=u'400x400', Category=category, Location=None)
    _install(monkeypatch, BuiltInParameter=_bips(*names), LocationCurve=type('LocationCurve', (), {}),
             ElementId=Namespace(InvalidElementId=_id(-1)),
             BuiltInCategory=Namespace(OST_StructuralColumns='columns', OST_StructuralFraming='beams',
                                       OST_StructuralFoundation='foundations', OST_Walls='walls',
                                       OST_Floors='floors'),
             FilteredElementCollector=lambda doc: _Collector({'columns': [column]}))
    rows = schedule_pro.collect_schedule(_Doc(column, _Element(7, Name=u'Level 1')), ['columns'])
    assert [(r['mark'], r['level']) for r in rows] == [(u'C1', u'Level 1')]


def test_bom_weighs_the_bars_of_a_host(monkeypatch):
    bar_type = _Element(5, {'REBAR_BAR_DIAMETER': _Param(16 * MM)})
    bar = _Element(2, {'REBAR_ELEM_TOTAL_LENGTH': _Param(10000 * MM)},
                   GetHostId=lambda: _id(1), GetTypeId=lambda: _id(5))
    db = _install(monkeypatch)
    monkeypatch.setattr(bom, 'DB', Namespace(
        BuiltInParameter=_bips('REBAR_BAR_DIAMETER', 'REBAR_ELEM_TOTAL_LENGTH'),
        FilteredElementCollector=lambda doc: _Collector({'Rebar': [bar]})))
    assert not hasattr(db, 'Structure')
    assert round(bom._build_rebar_index(_Doc(bar_type, bar))[1], 1) == 15.8


def test_cover_compliance_checks_each_bar_against_its_host(monkeypatch):
    host = _Element(1, {'CLEAR_COVER_BOTTOM': _Param(_id(10))}, Category=Namespace(Name=u'Floors'), Name=u'S1')
    bar = _Element(2, GetHostId=lambda: _id(1))
    _install(monkeypatch, BuiltInParameter=_bips(*_COVER_BIPS))
    monkeypatch.setattr(cover, 'element_name', lambda element: element.Name)
    monkeypatch.setattr(cover, 'DB', Namespace(FilteredElementCollector=lambda doc: _Collector({'Rebar': [bar]})))
    doc = _Doc(host, bar, _cover_type(10, 40))
    result = cover.analyse(doc, 40.0)
    assert [(r['host'], r['category'], r['cover_mm'], r['status']) for r in result] == [(u'S1', u'Floors', 40.0, u'OK')]
    assert cover.analyse(doc, 45.0)[0]['status'] == u'FAIL'


def test_schedule_impact_finds_schedules_and_their_sheets(monkeypatch):
    class Sheet(_Element):
        pass

    sheet = Sheet(20, SheetNumber=u'S-001', Name=u'Schedules')
    schedule = _Element(30, Name=u'Column Schedule',
                        Definition=Namespace(CategoryId=_id(-2001330), GetFieldCount=lambda: 4))
    placed = [Namespace(OwnerViewId=_id(20), ScheduleId=_id(30)) for _ in range(2)]
    monkeypatch.setattr(impact, 'DB', Namespace(
        ViewSchedule='schedule', ViewSheet=Sheet, ScheduleSheetInstance='instance',
        FilteredElementCollector=lambda doc: _Collector({'schedule': [schedule], 'instance': placed})))
    records = impact.analyse(_Doc(sheet, schedule), -2001330)
    assert [(r['schedule_name'], r['field_count'], r['sheets']) for r in records] == [
        (u'Column Schedule', 4, [(u'S-001', u'Schedules')])]


def test_auditor_reads_cover_from_the_host(monkeypatch):
    host = _Element(1, {'CLEAR_COVER_TOP': _Param(_id(10))})
    bar = _Element(2, GetHostId=lambda: _id(1))
    _install(monkeypatch, BuiltInParameter=_bips(*_COVER_BIPS))
    assert round(auditor._cover_mm(bar, _Doc(host, _cover_type(10, 30))), 6) == 30
