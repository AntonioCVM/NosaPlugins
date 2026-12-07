# -*- coding: utf-8 -*-
"""
nosa_utils.collectors
=====================
FilteredElementCollector wrappers.

All functions apply quick-filters (OfCategory / OfClass / WhereElementIsNotElementType)
BEFORE any Python-side filtering, following NOSA convention.
"""
from Autodesk.Revit import DB
from nosa_utils.telemetry import log_swallowed
_LOG = u'nosa_utils.collectors'


def collect_by_category(doc, bic, is_type=False, view=None):
    """Elements of a BuiltInCategory — instances or types, optionally in a view."""
    if view is not None:
        col = DB.FilteredElementCollector(doc, view.Id)
    else:
        col = DB.FilteredElementCollector(doc)
    col = col.OfCategory(bic)
    if is_type:
        col = col.WhereElementIsElementType()
    else:
        col = col.WhereElementIsNotElementType()
    return list(col.ToElements())


def collect_by_class(doc, cls, view=None):
    """Elements of a specific .NET class."""
    if view is not None:
        col = DB.FilteredElementCollector(doc, view.Id)
    else:
        col = DB.FilteredElementCollector(doc)
    return list(col.OfClass(cls).ToElements())


def collect_sheets(doc):
    """All ViewSheet elements, sorted by SheetNumber."""
    sheets = list(
        DB.FilteredElementCollector(doc)
        .OfClass(DB.ViewSheet)
        .ToElements()
    )
    return sorted(sheets, key=lambda s: s.SheetNumber or u'')


def collect_views(doc, exclude_templates=True, exclude_types=None, include_types=None):
    """Views in collector order; drops templates, `exclude_types`, and anything not in `include_types`."""
    result = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View).ToElements():
        try:
            if exclude_templates and v.IsTemplate:
                continue
            if exclude_types and v.ViewType in exclude_types:
                continue
            if include_types is not None and v.ViewType not in include_types:
                continue
            result.append(v)
        except Exception:
            log_swallowed(_LOG, u'collect_views')
    return result


def collect_view_templates(doc):
    """View templates of any view type, in collector order."""
    result = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View).ToElements():
        try:
            if v.IsTemplate:
                result.append(v)
        except Exception:
            log_swallowed(_LOG, u'collect_view_templates')
    return result


def template_id_of(view):
    """The view's ViewTemplateId, or None when no template is assigned."""
    tid = view.ViewTemplateId
    if tid is None or tid == DB.ElementId.InvalidElementId:
        return None
    return tid


def has_view_template(view):
    """True when the view has a view template assigned."""
    return template_id_of(view) is not None


def used_view_template_ids(doc):
    """Integer IDs of the templates assigned to at least one non-template view."""
    from nosa_utils.revit_helpers import get_id_value
    used = set()
    for v in collect_views(doc):
        try:
            tid = template_id_of(v)
            if tid is not None:
                used.add(get_id_value(tid))
        except Exception:
            log_swallowed(_LOG, u'used_view_template_ids')
    return used


def apply_view_template(view, template_id):
    """Assign `template_id` to `view` (inside a transaction); False if the id is None/invalid."""
    if template_id is None or template_id == DB.ElementId.InvalidElementId:
        return False
    view.ViewTemplateId = template_id
    return True


def collect_levels(doc):
    """All Level elements, sorted by elevation."""
    levels = list(
        DB.FilteredElementCollector(doc)
        .OfClass(DB.Level)
        .ToElements()
    )
    return sorted(levels, key=lambda lv: lv.Elevation)


def solid_fill_pattern(doc, log_key=None, log_where=u'solid_fill_pattern'):
    """First FillPatternElement whose pattern is solid fill, in collector order; None if none."""
    try:
        for fp in DB.FilteredElementCollector(doc).OfClass(DB.FillPatternElement).ToElements():
            if fp.GetFillPattern().IsSolidFill:
                return fp
    except Exception:
        log_swallowed(log_key or _LOG, log_where)
    return None


def collect_families(doc, category=None):
    """Family elements, optionally filtered by BuiltInCategory."""
    col = DB.FilteredElementCollector(doc).OfClass(DB.Family)
    families = list(col.ToElements())
    if category is not None:
        families = [f for f in families if f.FamilyCategoryId == DB.ElementId(category)]
    return families


def collect_family_symbols(doc, bic):
    """FamilySymbol elements of a BuiltInCategory."""
    return list(
        DB.FilteredElementCollector(doc)
        .OfClass(DB.FamilySymbol)
        .OfCategory(bic)
        .ToElements()
    )


def collect_worksets(doc):
    """User worksets (returns empty list if model is not workshared)."""
    try:
        if not doc.IsWorkshared:
            return []
        return list(
            DB.FilteredWorksetCollector(doc)
            .OfKind(DB.WorksetKind.UserWorkset)
            .ToWorksets()
        )
    except Exception:
        return []


def collect_rvt_links(doc):
    """RevitLinkType elements."""
    return list(
        DB.FilteredElementCollector(doc)
        .OfClass(DB.RevitLinkType)
        .ToElements()
    )


def collect_cad_imports(doc):
    """ImportInstance elements (CAD links and imports)."""
    return list(
        DB.FilteredElementCollector(doc)
        .OfClass(DB.ImportInstance)
        .ToElements()
    )


def placed_view_ids(doc, all_placed=False):
    """Integer IDs of views on any sheet — via viewports, or GetAllPlacedViews() when `all_placed`."""
    from nosa_utils.revit_helpers import get_id_value
    ids = set()
    for sheet in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet).ToElements():
        if all_placed:
            try:
                for vid in sheet.GetAllPlacedViews():
                    ids.add(get_id_value(vid))
            except Exception:
                log_swallowed(_LOG, u'placed_view_ids')
            continue
        for vp_id in sheet.GetAllViewports():
            try:
                vp = doc.GetElement(vp_id)
                if vp is not None:
                    ids.add(get_id_value(vp.ViewId))
            except Exception:
                log_swallowed(_LOG, u'placed_view_ids')
    return ids


def sheet_placed_view_ids(doc):
    """Integer IDs of every view on a sheet: viewports, GetAllPlacedViews() and schedule instances."""
    from nosa_utils.revit_helpers import get_id_value
    ids = placed_view_ids(doc) | placed_view_ids(doc, all_placed=True)
    instance_classes = []
    try:
        instance_classes.append(DB.ScheduleSheetInstance)
    except AttributeError:
        log_swallowed(_LOG, u'sheet_placed_view_ids.ScheduleSheetInstance')
    try:
        from Autodesk.Revit.DB.Electrical import PanelScheduleSheetInstance
        instance_classes.append(PanelScheduleSheetInstance)
    except ImportError:
        log_swallowed(_LOG, u'sheet_placed_view_ids.PanelScheduleSheetInstance')
    for cls in instance_classes:
        try:
            instances = DB.FilteredElementCollector(doc).OfClass(cls).ToElements()
        except Exception:
            log_swallowed(_LOG, u'sheet_placed_view_ids')
            continue
        for inst in instances:
            try:
                sid = getattr(inst, 'ScheduleId', None)
                if sid is not None:
                    ids.add(get_id_value(sid))
            except Exception:
                log_swallowed(_LOG, u'sheet_placed_view_ids')
    return ids


UNPLACED_SKIP_TYPE_NAMES = ('Schedule', 'ColumnSchedule', 'PanelSchedule', 'Legend',
                            'DrawingSheet', 'ProjectBrowser', 'SystemBrowser',
                            'Internal', 'Undefined')


def _view_types_by_name(names):
    types = set()
    for name in names or ():
        try:
            types.add(getattr(DB.ViewType, name))
        except AttributeError:
            log_swallowed(_LOG, u'_view_types_by_name')
    return types


def _dependent_view_ids(view, view_filter):
    from nosa_utils.revit_helpers import get_id_value
    found = {}
    try:
        for eid in view.GetDependentViewIds():
            found[get_id_value(eid)] = eid
    except Exception:  # AttributeError on API without it, InvalidOperation on odd views
        log_swallowed(_LOG, u'_dependent_view_ids.GetDependentViewIds')
    if view_filter is not None:
        try:
            for eid in view.GetDependentElements(view_filter):
                found[get_id_value(eid)] = eid
        except Exception:  # AttributeError before Revit 2018.1
            log_swallowed(_LOG, u'_dependent_view_ids.GetDependentElements')
    found.pop(get_id_value(view.Id), None)
    return found


def _deletes_placed_view(doc, view, placed, view_filter, memo, visiting):
    from nosa_utils.revit_helpers import get_id_value
    vid = get_id_value(view.Id)
    if vid in memo:
        return memo[vid]
    if vid in visiting:
        return False
    visiting.add(vid)
    unsafe = False
    for child_int, child_id in _dependent_view_ids(view, view_filter).items():
        if child_int in placed:
            unsafe = True
            break
        child = doc.GetElement(child_id)
        if child is not None and _deletes_placed_view(doc, child, placed, view_filter,
                                                      memo, visiting):
            unsafe = True
            break
    visiting.discard(vid)
    memo[vid] = unsafe
    return unsafe


def _can_delete(doc, element_id):
    try:
        return bool(DB.DocumentValidation.CanDeleteElement(doc, element_id))
    except Exception:
        log_swallowed(_LOG, u'_can_delete')
    return True


def unplaced_views(doc, skip_type_names=UNPLACED_SKIP_TYPE_NAMES, only_ids=None, stats=None):
    """Deletable non-template views on no sheet whose deletion would not delete any placed view."""
    from nosa_utils.revit_helpers import get_id_value
    placed = sheet_placed_view_ids(doc)
    skip_types = _view_types_by_name(skip_type_names)
    try:
        view_filter = DB.ElementClassFilter(DB.View)
    except Exception:
        log_swallowed(_LOG, u'unplaced_views.ElementClassFilter')
        view_filter = None
    memo = {}
    protected = not_deletable = 0
    result = []
    for v in collect_views(doc, exclude_types=skip_types):
        try:
            if isinstance(v, DB.ViewSheet):
                continue
            vid = get_id_value(v.Id)
            if only_ids is not None and vid not in only_ids:
                continue
            if vid in placed:
                continue
            if not _can_delete(doc, v.Id):
                not_deletable += 1
                continue
            if _deletes_placed_view(doc, v, placed, view_filter, memo, set()):
                protected += 1
                continue
            result.append(v)
        except Exception:
            log_swallowed(_LOG, u'unplaced_views')
    if stats is not None:
        stats['protected'] = protected
        stats['not_deletable'] = not_deletable
    return result
