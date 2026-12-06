# -*- coding: utf-8 -*-
"""Revit-free tests for the view / view-template helpers in nosa_utils.collectors."""
import os
import sys
import unittest

_LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from tests_support import revit_stubs  # noqa: E402


class FakeId(object):
    def __init__(self, value):
        self.Value = value

    def __eq__(self, other):
        return isinstance(other, FakeId) and other.Value == self.Value

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return hash(self.Value)


INVALID = FakeId(-1)
VT = revit_stubs.namespace(FloorPlan='FloorPlan', Section='Section',
                           Legend='Legend', DrawingSheet='DrawingSheet',
                           PanelSchedule='PanelSchedule')


class View(object):
    def __init__(self, vid, name, view_type, is_template=False, template=None):
        self.Id = FakeId(vid)
        self.Name = name
        self.ViewType = view_type
        self.IsTemplate = is_template
        self.ViewTemplateId = template.Id if template is not None else INVALID


class BrokenView(View):
    @property
    def IsTemplate(self):
        raise RuntimeError('element deleted')

    @IsTemplate.setter
    def IsTemplate(self, value):
        pass


class ViewSheet(View):
    def __init__(self, vid, viewport_ids=(), placed=None):
        View.__init__(self, vid, 'S%d' % vid, VT.DrawingSheet)
        self._viewports = [FakeId(x) for x in viewport_ids]
        self._placed = placed

    def GetAllViewports(self):
        return list(self._viewports)

    def GetAllPlacedViews(self):
        if self._placed is None:
            raise RuntimeError('not supported')
        return [FakeId(x) for x in self._placed]


class Viewport(object):
    def __init__(self, vid, view_id):
        self.Id = FakeId(vid)
        self.ViewId = FakeId(view_id)


class DepView(View):
    def __init__(self, vid, name, view_type, dependent_ids=(), owned_ids=None):
        View.__init__(self, vid, name, view_type)
        self._dependent = [FakeId(x) for x in dependent_ids]
        self._owned = owned_ids

    def GetDependentViewIds(self):
        return list(self._dependent)

    def GetDependentElements(self, element_filter):
        if self._owned is None:
            raise AttributeError('GetDependentElements')
        return [FakeId(x) for x in self._owned]


class ScheduleSheetInstance(object):
    def __init__(self, vid, schedule_id):
        self.Id = FakeId(vid)
        self.ScheduleId = FakeId(schedule_id)


NOT_DELETABLE = set()


ELEMENTS = []


class FakeCollector(object):
    def __init__(self, doc):
        self._cls = None

    def OfClass(self, cls):
        self._cls = cls
        return self

    def ToElements(self):
        return [e for e in ELEMENTS if isinstance(e, self._cls)]


class FakeDoc(object):
    def GetElement(self, eid):
        for e in ELEMENTS:
            if e.Id == eid:
                return e
        return None


DB, _ = revit_stubs.install_revit_stubs(db_attrs=dict(
    FilteredElementCollector=FakeCollector,
    View=View,
    ViewSheet=ViewSheet,
    ViewType=VT,
    ElementId=revit_stubs.namespace(InvalidElementId=INVALID),
    ScheduleSheetInstance=ScheduleSheetInstance,
    ElementClassFilter=lambda cls: ('class-filter', cls),
    DocumentValidation=revit_stubs.namespace(
        CanDeleteElement=lambda doc, eid: eid.Value not in NOT_DELETABLE),
    Transaction=object,
    BuiltInParameter=object,
    StorageType=object,
))

collectors = revit_stubs.load_module(
    'nosa_utils_collectors_under_test',
    os.path.join(_LIB, 'nosa_utils', 'collectors.py'))

DOC = FakeDoc()
TPL_PLAN = View(10, 'Plan Template', VT.FloorPlan, is_template=True)
TPL_UNUSED = View(11, 'Unused Template', VT.Section, is_template=True)
PLAN_A = View(20, 'Level 1', VT.FloorPlan, template=TPL_PLAN)
PLAN_B = View(21, 'Level 2', VT.FloorPlan)
SECTION = View(22, 'Section 1', VT.Section)
LEGEND = View(23, 'Legend', VT.Legend)
BROKEN = BrokenView(24, 'Broken', VT.FloorPlan)
SHEET_1 = ViewSheet(30, viewport_ids=[40, 41, 99], placed=[20, 23])
SHEET_2 = ViewSheet(31, viewport_ids=[42], placed=None)
VP_A = Viewport(40, 20)
VP_LEG = Viewport(41, 23)
VP_SEC = Viewport(42, 22)

ALL = [TPL_PLAN, TPL_UNUSED, PLAN_A, PLAN_B, SECTION, LEGEND, BROKEN,
       SHEET_1, SHEET_2, VP_A, VP_LEG, VP_SEC]


class CollectorTests(unittest.TestCase):

    def setUp(self):
        ELEMENTS[:] = ALL

    def test_collect_views_excludes_templates_and_broken_views(self):
        views = collectors.collect_views(DOC)
        self.assertEqual(views, [PLAN_A, PLAN_B, SECTION, LEGEND, SHEET_1, SHEET_2])

    def test_collect_views_can_keep_templates(self):
        views = collectors.collect_views(DOC, exclude_templates=False)
        self.assertIn(TPL_PLAN, views)
        self.assertIn(TPL_UNUSED, views)

    def test_collect_views_exclude_types(self):
        views = collectors.collect_views(DOC, exclude_types=(VT.Legend, VT.DrawingSheet))
        self.assertEqual(views, [PLAN_A, PLAN_B, SECTION])

    def test_collect_views_include_types(self):
        self.assertEqual(collectors.collect_views(DOC, include_types=(VT.FloorPlan,)),
                         [PLAN_A, PLAN_B])
        self.assertEqual(collectors.collect_views(DOC, include_types=()), [])

    def test_collect_views_keeps_collector_order(self):
        ELEMENTS[:] = [SECTION, PLAN_B, PLAN_A]
        self.assertEqual(collectors.collect_views(DOC), [SECTION, PLAN_B, PLAN_A])

    def test_collect_view_templates(self):
        self.assertEqual(collectors.collect_view_templates(DOC), [TPL_PLAN, TPL_UNUSED])

    def test_template_id_of_and_has_view_template(self):
        self.assertEqual(collectors.template_id_of(PLAN_A), TPL_PLAN.Id)
        self.assertIsNone(collectors.template_id_of(PLAN_B))
        self.assertTrue(collectors.has_view_template(PLAN_A))
        self.assertFalse(collectors.has_view_template(PLAN_B))

    def test_template_id_of_none_id(self):
        view = View(50, 'x', VT.FloorPlan)
        view.ViewTemplateId = None
        self.assertIsNone(collectors.template_id_of(view))

    def test_used_view_template_ids(self):
        self.assertEqual(collectors.used_view_template_ids(DOC), {10})

    def test_apply_view_template(self):
        view = View(51, 'New plan', VT.FloorPlan)
        self.assertTrue(collectors.apply_view_template(view, TPL_PLAN.Id))
        self.assertEqual(view.ViewTemplateId, TPL_PLAN.Id)

    def test_apply_view_template_ignores_missing_id(self):
        view = View(52, 'New plan', VT.FloorPlan, template=TPL_PLAN)
        self.assertFalse(collectors.apply_view_template(view, None))
        self.assertFalse(collectors.apply_view_template(view, INVALID))
        self.assertEqual(view.ViewTemplateId, TPL_PLAN.Id)

    def test_placed_view_ids_via_viewports_skips_missing_viewports(self):
        self.assertEqual(collectors.placed_view_ids(DOC), {20, 23, 22})

    def test_placed_view_ids_all_placed_skips_failing_sheets(self):
        self.assertEqual(collectors.placed_view_ids(DOC, all_placed=True), {20, 23})


PRIMARY = DepView(60, 'Primary', VT.FloorPlan, dependent_ids=[61], owned_ids=[60, 61])
DEPENDENT = DepView(61, 'Primary - Dependent 1', VT.FloorPlan, owned_ids=[])
PARENT = DepView(62, 'Parent', VT.FloorPlan, owned_ids=[62, 63])
CALLOUT = DepView(63, 'Callout', VT.FloorPlan, owned_ids=[63, 64])
NESTED = DepView(64, 'Nested callout', VT.FloorPlan, owned_ids=[])
FREE = DepView(65, 'Free plan', VT.FloorPlan, owned_ids=[])
PANEL_PLACED = DepView(66, 'Panel A', VT.PanelSchedule, owned_ids=[])
PANEL_FREE = DepView(67, 'Panel B', VT.PanelSchedule, owned_ids=[])
LOCKED = DepView(68, 'Locked', VT.FloorPlan, owned_ids=[])
OLD_API = DepView(69, 'Old API', VT.FloorPlan, owned_ids=None)
TPL_DEP = View(70, 'Template', VT.FloorPlan, is_template=True)
SHEET_D = ViewSheet(80, viewport_ids=[90, 91], placed=[61, 64])
VP_DEP = Viewport(90, 61)
VP_NESTED = Viewport(91, 64)
SSI_PANEL = ScheduleSheetInstance(92, 66)

DEP_ALL = [PRIMARY, DEPENDENT, PARENT, CALLOUT, NESTED, FREE, PANEL_PLACED,
           PANEL_FREE, LOCKED, OLD_API, TPL_DEP, SHEET_D, VP_DEP, VP_NESTED, SSI_PANEL]
NARROW_SKIP = ('DrawingSheet', 'Legend')


class UnplacedViewsTests(unittest.TestCase):

    def setUp(self):
        ELEMENTS[:] = DEP_ALL
        NOT_DELETABLE.clear()
        NOT_DELETABLE.add(68)

    def test_sheet_placed_view_ids_includes_schedule_instances(self):
        self.assertEqual(collectors.sheet_placed_view_ids(DOC), {61, 64, 66})

    def test_excludes_views_owning_placed_views_at_any_depth(self):
        stats = {}
        views = collectors.unplaced_views(DOC, stats=stats)
        self.assertEqual(views, [FREE, OLD_API])
        self.assertEqual(stats, {'protected': 3, 'not_deletable': 1})

    def test_narrow_skip_list_keeps_unplaced_panel_schedules_only(self):
        views = collectors.unplaced_views(DOC, NARROW_SKIP)
        self.assertEqual(views, [FREE, PANEL_FREE, OLD_API])

    def test_only_ids_restricts_candidates(self):
        views = collectors.unplaced_views(DOC, NARROW_SKIP, only_ids={60, 65, 66})
        self.assertEqual(views, [FREE])


if __name__ == '__main__':
    unittest.main()
