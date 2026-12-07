# -*- coding: utf-8 -*-
"""Tools that did nothing because they asked the API for names that do not exist (B1-B14)."""
import os
import sys
import unittest

_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(_ROOT, 'lib'))


def _button(*parts):
    return os.path.join(_ROOT, 'NOSA.tab', *parts)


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
    connections = revit_stubs.load_module('names_connections', os.path.join(
        _QA_LIB, 'model_health', 'logic_connection_checker.py'))
    analytical = revit_stubs.load_module('names_analytical', os.path.join(
        _QA_LIB, 'model_health', 'logic_analytical_health.py'))
    drawing = revit_stubs.load_module('names_drawing', os.path.join(
        _QA_LIB, 'structural_qa', 'logic_drawing_checker.py'))
    loads = revit_stubs.load_module('names_loads', _button(
        'Foundations.panel', 'PileTools.pulldown', 'PilecapLoadChecker.pushbutton', 'lib', 'logic.py'))
    pilecap = revit_stubs.load_module('names_pilecap', _button(
        'Foundations.panel', 'PileTools.pulldown', 'CreatePilecapType.pushbutton', 'lib', 'logic.py'))
    sheets_logic = revit_stubs.load_module('names_sheets', _button(
        'Foundations.panel', 'PileTools.pulldown', 'PileMaster.pushbutton', 'lib', 'logic_sheets.py'))
    guard = revit_stubs.load_module('names_guard', _button(
        'Documentation.panel', 'ViewHub.pushbutton', 'lib', 'view_templates', 'logic_template_guard.py'))
    annotation = revit_stubs.load_module('names_annotation', _button(
        'Documentation.panel', 'Annotations.pulldown', 'AnnotationSuite.pushbutton', 'lib',
        'logic_annotation_batch.py'))
    revisions = revit_stubs.load_module('names_revisions', _button(
        'Documentation.panel', 'IssueWorkflowHub.pushbutton', 'lib', 'logic_revision_tracker.py'))

from nosa_utils.rebar_read import host_cover_mm  # noqa: E402
from nosa_utils.revit_helpers import level_id_of  # noqa: E402

MM = 1.0 / 304.8
_MISSING = object()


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


def _install(test, **db_attrs):
    """Revit as IronPython sees it: DB has no Structure attribute until the namespace is imported."""
    db = revit_stubs.stub_module('Autodesk.Revit.DB', db_attrs)
    structure = revit_stubs.stub_module('Autodesk.Revit.DB.Structure', {'Rebar': 'Rebar'})
    test._patch_item(sys.modules, 'Autodesk', revit_stubs.stub_module('Autodesk'))
    test._patch_item(sys.modules, 'Autodesk.Revit', revit_stubs.stub_module('Autodesk.Revit', {'DB': db}))
    test._patch_item(sys.modules, 'Autodesk.Revit.DB', db)
    test._patch_item(sys.modules, 'Autodesk.Revit.DB.Structure', structure)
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


# ── B6-B14 ────────────────────────────────────────────────────────────────────

class _IntParam(_Param):
    IsReadOnly = False
    StorageType = 'double'

    def AsInteger(self):
        return self.value


class _Transaction(object):
    def __init__(self, log, name):
        self.log, self.name = log, name

    def __enter__(self):
        self.log.append(self.name)
        return self

    def __exit__(self, *exc):
        return False


class _NetList(list):
    def Add(self, item):
        self.append(item)


class _GenericList(object):
    def __getitem__(self, item_type):
        return _NetList


def _by_category(test, module, elements, **db_attrs):
    categories = dict((name, name) for name in ('OST_StructuralColumns', 'OST_StructuralFraming',
                                                 'OST_StructuralFoundation', 'OST_Walls', 'OST_Floors'))
    db_attrs.setdefault('FilteredElementCollector', lambda doc, view_id=None: _Collector(elements))
    test._patch(module, 'DB', Namespace(BuiltInCategory=Namespace(**categories),
                                        ElementId=Namespace(InvalidElementId=_id(-1)), **db_attrs))


class ApiNamesReportsTest(unittest.TestCase):

    def _patch(self, obj, name, value):
        old = getattr(obj, name, _MISSING)
        if old is _MISSING:
            self.addCleanup(delattr, obj, name)
        else:
            self.addCleanup(setattr, obj, name, old)
        setattr(obj, name, value)

    def _patch_item(self, mapping, key, value):
        old = mapping.get(key, _MISSING)
        if old is _MISSING:
            self.addCleanup(mapping.pop, key, None)
        else:
            self.addCleanup(mapping.__setitem__, key, old)
        mapping[key] = value

    def test_level_id_of_reads_every_level_parameter(self):
        for bip in _LEVEL_BIPS:
            with self.subTest(bip=bip):
                _install(self, BuiltInParameter=_bips(*_LEVEL_BIPS))
                element = _Element(1, {bip: _Param(_id(7))})
                self.assertEqual(level_id_of(element).Value, 7)

    def test_level_id_of_ignores_unset_levels(self):
        _install(self, BuiltInParameter=_bips(*_LEVEL_BIPS))
        self.assertIsNone(level_id_of(_Element(1, {'LEVEL_PARAM': _Param(_id(-1))})))

    def test_host_cover_is_the_smallest_face_cover(self):
        _install(self, BuiltInParameter=_bips(*_COVER_BIPS))
        host = _Element(1, {'CLEAR_COVER_TOP': _Param(_id(10)), 'CLEAR_COVER_BOTTOM': _Param(_id(11))})
        doc = _Doc(_cover_type(10, 50), _cover_type(11, 40))
        self.assertEqual(round(host_cover_mm(doc, host), 6), 40)
        self.assertIsNone(host_cover_mm(doc, _Element(2)))

    def test_schedule_pro_returns_a_row_per_element(self):
        names = _LEVEL_BIPS + ('ALL_MODEL_MARK', 'CURVE_ELEM_LENGTH', 'INSTANCE_LENGTH_PARAM',
                               'STRUCTURAL_MATERIAL_PARAM')
        category = Namespace(Name=u'Structural Columns')
        column = _Element(1, {'ALL_MODEL_MARK': _Param(u'C1'), 'FAMILY_BASE_LEVEL_PARAM': _Param(_id(7))},
                          Name=u'400x400', Category=category, Location=None)
        _install(self, BuiltInParameter=_bips(*names), LocationCurve=type('LocationCurve', (), {}),
                 ElementId=Namespace(InvalidElementId=_id(-1)),
                 BuiltInCategory=Namespace(OST_StructuralColumns='columns', OST_StructuralFraming='beams',
                                           OST_StructuralFoundation='foundations', OST_Walls='walls',
                                           OST_Floors='floors'),
                 FilteredElementCollector=lambda doc: _Collector({'columns': [column]}))
        rows = schedule_pro.collect_schedule(_Doc(column, _Element(7, Name=u'Level 1')), ['columns'])
        self.assertEqual([(r['mark'], r['level']) for r in rows], [(u'C1', u'Level 1')])

    def test_bom_weighs_the_bars_of_a_host(self):
        bar_type = _Element(5, {'REBAR_BAR_DIAMETER': _Param(16 * MM)})
        bar = _Element(2, {'REBAR_ELEM_TOTAL_LENGTH': _Param(10000 * MM)},
                       GetHostId=lambda: _id(1), GetTypeId=lambda: _id(5))
        db = _install(self)
        self._patch(bom, 'DB', Namespace(
            BuiltInParameter=_bips('REBAR_BAR_DIAMETER', 'REBAR_ELEM_TOTAL_LENGTH'),
            FilteredElementCollector=lambda doc: _Collector({'Rebar': [bar]})))
        self.assertFalse(hasattr(db, 'Structure'))
        self.assertEqual(round(bom._build_rebar_index(_Doc(bar_type, bar))[1], 1), 15.8)

    def test_cover_compliance_checks_each_bar_against_its_host(self):
        host = _Element(1, {'CLEAR_COVER_BOTTOM': _Param(_id(10))}, Category=Namespace(Name=u'Floors'), Name=u'S1')
        bar = _Element(2, GetHostId=lambda: _id(1))
        _install(self, BuiltInParameter=_bips(*_COVER_BIPS))
        self._patch(cover, 'element_name', lambda element: element.Name)
        self._patch(cover, 'DB', Namespace(FilteredElementCollector=lambda doc: _Collector({'Rebar': [bar]})))
        doc = _Doc(host, bar, _cover_type(10, 40))
        result = cover.analyse(doc, 40.0)
        self.assertEqual([(r['host'], r['category'], r['cover_mm'], r['status']) for r in result],
                         [(u'S1', u'Floors', 40.0, u'OK')])
        self.assertEqual(cover.analyse(doc, 45.0)[0]['status'], u'FAIL')

    def test_schedule_impact_finds_schedules_and_their_sheets(self):
        class Sheet(_Element):
            pass

        sheet = Sheet(20, SheetNumber=u'S-001', Name=u'Schedules')
        schedule = _Element(30, Name=u'Column Schedule',
                            Definition=Namespace(CategoryId=_id(-2001330), GetFieldCount=lambda: 4))
        placed = [Namespace(OwnerViewId=_id(20), ScheduleId=_id(30)) for _ in range(2)]
        self._patch(impact, 'DB', Namespace(
            ViewSchedule='schedule', ViewSheet=Sheet, ScheduleSheetInstance='instance',
            FilteredElementCollector=lambda doc: _Collector({'schedule': [schedule], 'instance': placed})))
        records = impact.analyse(_Doc(sheet, schedule), -2001330)
        self.assertEqual([(r['schedule_name'], r['field_count'], r['sheets']) for r in records], [
            (u'Column Schedule', 4, [(u'S-001', u'Schedules')])])

    def test_auditor_reads_cover_from_the_host(self):
        host = _Element(1, {'CLEAR_COVER_TOP': _Param(_id(10))})
        bar = _Element(2, GetHostId=lambda: _id(1))
        _install(self, BuiltInParameter=_bips(*_COVER_BIPS))
        self.assertEqual(round(auditor._cover_mm(bar, _Doc(host, _cover_type(10, 30))), 6), 30)

    def test_connection_checker_flags_beams_without_a_usage(self):
        _install(self)
        sys.modules['Autodesk.Revit.DB.Structure'].StructuralInstanceUsage = Namespace(Undefined=0, Girder=1)
        beams = [_Element(1, Name=u'B1', StructuralUsage=0, LevelId=_id(-1)),
                 _Element(2, Name=u'B2', StructuralUsage=1, LevelId=_id(-1))]
        _by_category(self, connections, {'OST_StructuralFraming': beams})
        self.assertEqual([r['id'] for r in connections.check_structural_usage(_Doc())], [1])

    def test_connection_checker_reads_column_attachment(self):
        column = _Element(1, {'COLUMN_BASE_ATTACHED_PARAM': _IntParam(0), 'COLUMN_TOP_ATTACHED_PARAM': _IntParam(1)},
                          Name=u'C1', LevelId=_id(-1))
        _by_category(self, connections, {'OST_StructuralColumns': [column]},
                     BuiltInParameter=_bips('COLUMN_BASE_ATTACHED_PARAM', 'COLUMN_TOP_ATTACHED_PARAM'))
        self.assertEqual([r['check'] for r in connections.check_column_attachment(_Doc())],
                         [u'Column base not attached'])

    def test_analytical_health_reads_the_enable_flag(self):
        column = _Element(1, {'STRUCTURAL_ANALYTICAL_MODEL': _IntParam(0)}, Category=None)
        _by_category(self, analytical, {'OST_StructuralColumns': [column]},
                     BuiltInParameter=_bips('STRUCTURAL_ANALYTICAL_MODEL', 'ALL_MODEL_MARK', 'FAMILY_LEVEL_PARAM',
                                            'LEVEL_PARAM', 'SCHEDULE_LEVEL_PARAM'))
        self.assertEqual([r['id'] for r in analytical.check_analytical_disabled(_Doc())], [1])

    def test_drawing_checker_skips_tagged_elements(self):
        tag = Namespace(GetTaggedLocalElementIds=lambda: [_id(1)])
        elements = {'tag': [tag], 'OST_StructuralColumns': [_Element(1, Name=u'Tagged'), _Element(2, Name=u'Bare')]}
        _by_category(self, drawing, elements, IndependentTag='tag')
        result = drawing.check_untagged_structural(_Doc(), Namespace(Id=_id(9)))
        self.assertEqual((result.count, result.detail), (1, [u'Bare']))

    def test_load_checker_lists_the_foundation_dimensions(self):
        cap = _Element(1, {'STRUCTURAL_FOUNDATION_THICKNESS': _IntParam(900 * MM),
                           'STRUCTURAL_FOUNDATION_WIDTH': _IntParam(2000 * MM)})
        self._patch(loads, 'element_id_from_int', _id)
        self._patch(loads, 'DB', Namespace(
            BuiltInParameter=_bips('STRUCTURAL_FOUNDATION_THICKNESS', 'STRUCTURAL_FOUNDATION_WIDTH',
                                   'STRUCTURAL_FOUNDATION_LENGTH'),
            StorageType=Namespace(Double='double')))
        rows = loads.get_editable_params(_Doc(cap), 1)
        self.assertEqual([(r['name'], r['value']) for r in rows], [('Thickness', 900.0), ('Width', 2000.0)])

    def test_template_guard_names_the_sheet_of_a_view(self):
        class Sheet(_Element):
            pass

        sheet = Sheet(20, SheetNumber=u'S-001', GetAllPlacedViews=lambda: [_id(5)])
        placed = _Element(5, Name=u'Plan', ViewType='FloorPlan', CropBoxActive=False)
        loose = _Element(6, Name=u'Spare', ViewType='FloorPlan', CropBoxActive=False)
        self._patch(guard, 'DB', Namespace(ViewSheet=Sheet,
                                           FilteredElementCollector=lambda doc: _Collector({Sheet: [sheet]})))
        self._patch(guard, '_collect_views', lambda doc: [placed, loose])
        self.assertEqual([(r['view'], r['sheet']) for r in guard.check_crop_region(_Doc(), {})],
                         [(u'Plan', u'S-001')])
        sheets = guard._sheet_numbers_by_view(_Doc())
        self.assertEqual(guard._sheet_for_view(sheets, loose), u'—')

    def test_annotation_batch_filters_spot_elevation_types(self):
        elevation, slope = Namespace(StyleType='elevation'), Namespace(StyleType='slope')
        self._patch(annotation, 'DB', Namespace(
            SpotDimensionType='spot', DimensionStyleType=Namespace(SpotElevation='elevation'),
            FilteredElementCollector=lambda doc: _Collector({'spot': [elevation, slope]})))
        self.assertEqual(annotation.get_spot_elevation_types(_Doc()), [elevation])

    def test_annotation_batch_places_spot_elevations_in_a_transaction(self):
        log, placed = [], []
        box = Namespace(Min=Namespace(X=0.0, Y=0.0, Z=0.0), Max=Namespace(X=2.0, Y=2.0, Z=3.0))
        column = _Element(1, get_BoundingBox=lambda view: box)
        _by_category(self, annotation, {'OST_StructuralColumns': [column]},
                     ViewType=Namespace(FloorPlan='plan', CeilingPlan='ceiling'),
                     XYZ=lambda x, y, z: (x, y, z), Reference=lambda element: element)
        self._patch(annotation, 'nosa_tx', Namespace(
            nosa_transaction=lambda doc, name: _Transaction(log, name)))
        doc = Namespace(Create=Namespace(NewSpotElevation=lambda *args: placed.append(args)))
        view = Namespace(Id=_id(9), ViewType='plan')
        self.assertEqual(annotation.batch_spot_elevations(doc, [view]), {'created': 1, 'skipped': 0, 'failed': 0})
        self.assertEqual(len(placed), 1)
        self.assertEqual(log, [u'NOSA — Spot Elevations'])

    def test_revision_tracker_edits_the_additional_revisions(self):
        class Sheet(_Element):
            def GetAdditionalRevisionIds(self):
                return list(self.revisions)

            def SetAdditionalRevisionIds(self, ids):
                self.revisions = list(ids)

        sheet = Sheet(20, revisions=[_id(1)])
        self._patch_item(sys.modules, 'System', revit_stubs.stub_module('System'))
        self._patch_item(sys.modules, 'System.Collections', revit_stubs.stub_module('System.Collections'))
        self._patch_item(sys.modules, 'System.Collections.Generic',
                         revit_stubs.stub_module('System.Collections.Generic', {'List': _GenericList()}))
        self._patch(revisions, 'DB', Namespace(ElementId='id'))
        self._patch(revisions, 'nosa_tx', Namespace(revit_transaction=lambda name: _Transaction([], name)))
        doc = _Doc(sheet)
        self.assertEqual(revisions.add_revision_to_sheets(doc, _id(2), [_id(20)]), 1)
        self.assertEqual(revisions.add_revision_to_sheets(doc, _id(2), [_id(20)]), 0)
        self.assertEqual([r.Value for r in sheet.revisions], [1, 2])
        self.assertEqual(revisions.remove_revision_from_sheets(doc, _id(1), [_id(20)]), 1)
        self.assertEqual(revisions.remove_revision_from_sheets(doc, _id(1), [_id(20)]), 0)
        self.assertEqual([r.Value for r in sheet.revisions], [2])

    def test_sheet_visibility_enables_group_variance_once(self):
        for varies, calls in [(False, 1), (True, 0)]:
            with self.subTest(varies=varies, calls=calls):
                self._check_sheet_visibility(varies, calls)

    def _check_sheet_visibility(self, varies, calls):
        class Definition(object):
            VariesAcrossGroups = varies
            changed = []

            def SetAllowVaryBetweenGroups(self, doc, allow):
                self.changed.append(allow)

        definition = Definition()
        definition.changed = []
        element = _Element(1, LookupParameter=lambda name: Namespace(Definition=definition))
        element.get_BoundingBox = lambda view: None
        self._patch(sheets_logic, 'DB', Namespace(InternalDefinition=Definition))
        self._patch(sheets_logic, 'nosa_tx', Namespace(revit_transaction=lambda name: _Transaction([], name)))
        logic = sheets_logic.SheetLogic(_Doc())
        self._patch(logic, 'ensure_parameters', lambda names, categories: (0, None))
        logic.update_visibility([element], {u'A': Namespace(get_BoundingBox=lambda view: None)})
        self.assertEqual(len(definition.changed), calls)

    def test_cap_slab_reports_the_floor_error(self):
        for create in ['_create_cap_slab_rect', '_create_cap_slab_polygon']:
            with self.subTest(create=create):
                self._check_cap_slab_error(create)

    def _check_cap_slab_error(self, create):
        def fail(*args):
            raise ValueError(u'curve loop is not planar')

        self._patch_item(sys.modules, 'System', revit_stubs.stub_module('System'))
        self._patch_item(sys.modules, 'System.Collections', revit_stubs.stub_module('System.Collections'))
        self._patch_item(sys.modules, 'System.Collections.Generic',
                         revit_stubs.stub_module('System.Collections.Generic', {'List': _GenericList()}))
        self._patch(pilecap, 'DB', Namespace(
            XYZ=lambda x, y, z: (x, y, z), Line=Namespace(CreateBound=lambda a, b: (a, b)),
            CurveLoop=lambda: Namespace(Append=lambda line: None), Floor=Namespace(Create=fail)))
        args = (_Doc(), 0.0, 0.0, 0.0, 1000, 1000, _id(1), _id(2))
        if create == '_create_cap_slab_polygon':
            args = (_Doc(), [(0, 0), (1000, 0), (0, 1000)], 0.0, 0.0, 0.0, _id(1), _id(2))
        with self.assertRaises(ValueError):
            getattr(pilecap, create)(*args)


if __name__ == '__main__':
    unittest.main()
