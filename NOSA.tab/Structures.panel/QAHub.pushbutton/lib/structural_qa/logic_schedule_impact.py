# -*- coding: utf-8 -*-
import os
import sys

from Autodesk.Revit import DB

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

from nosa_utils.revit_helpers import get_id_value
from nosa_utils.telemetry import log_swallowed
_LOG = u'StructuralQA/schedule_impact'

def _schedulable_bics():
    return [
        DB.BuiltInCategory.OST_StructuralColumns,
        DB.BuiltInCategory.OST_StructuralFraming,
        DB.BuiltInCategory.OST_StructuralFoundation,
        DB.BuiltInCategory.OST_Floors,
        DB.BuiltInCategory.OST_Walls,
        DB.BuiltInCategory.OST_Doors,
        DB.BuiltInCategory.OST_Windows,
        DB.BuiltInCategory.OST_Rooms,
        DB.BuiltInCategory.OST_Furniture,
        DB.BuiltInCategory.OST_GenericModel,
        DB.BuiltInCategory.OST_Rebar,
    ]


def get_schedulable_categories(doc):
    """Return list of (display_name, DB.Category) for categories that have schedules."""
    result = []
    try:
        for bic in _schedulable_bics():
            try:
                cat = DB.Category.GetCategory(doc, bic)
                if cat:
                    result.append((cat.Name, cat))
            except Exception:
                log_swallowed(_LOG, u'get_schedulable_categories')
    except Exception:
        log_swallowed(_LOG, u'get_schedulable_categories#2')
    # Also add any extra categories found in existing schedules
    try:
        for vs in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule).ToElements():
            try:
                cat = DB.Category.GetCategory(doc, vs.Definition.CategoryId)
                if cat is not None:
                    result.append((cat.Name, cat))
            except Exception:
                log_swallowed(_LOG, u'get_schedulable_categories#3')
    except Exception:
        log_swallowed(_LOG, u'get_schedulable_categories#4')
    by_name = dict(result)
    return sorted(by_name.items(), key=lambda x: x[0])

def find_schedules_for_category(doc, category_id):
    """Return list of ViewSchedule that schedule the given category."""
    result = []
    try:
        for vs in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule).ToElements():
            try:
                if get_id_value(vs.Definition.CategoryId) == category_id:
                    result.append(vs)
            except Exception:
                log_swallowed(_LOG, u'find_schedules_for_category')
    except Exception:
        log_swallowed(_LOG, u'find_schedules_for_category#2')
    return result


def sheets_by_schedule(doc):
    """{schedule id: [(sheet_number, sheet_name)]} for every schedule placed on a sheet."""
    placed = {}
    try:
        for instance in DB.FilteredElementCollector(doc).OfClass(DB.ScheduleSheetInstance).ToElements():
            try:
                sheet = doc.GetElement(instance.OwnerViewId)
                if not isinstance(sheet, DB.ViewSheet):
                    continue
                entry = (sheet.SheetNumber, sheet.Name)
                sheets = placed.setdefault(get_id_value(instance.ScheduleId), [])
                if entry not in sheets:
                    sheets.append(entry)
            except Exception:
                log_swallowed(_LOG, u'sheets_by_schedule')
    except Exception:
        log_swallowed(_LOG, u'sheets_by_schedule#2')
    return placed

def analyse(doc, category_id):
    """
    Return list of impact records:
    {'schedule_name': ..., 'field_count': n, 'sheet_count': m, 'sheets': [(no, name), ...]}
    """
    schedules = find_schedules_for_category(doc, category_id)
    placed = sheets_by_schedule(doc)
    records = []
    for vs in schedules:
        try:
            field_count = vs.Definition.GetFieldCount()
        except Exception:
            field_count = 0
        sheets = sorted(placed.get(get_id_value(vs.Id), []))
        records.append({
            'schedule_name': vs.Name,
            'field_count':   field_count,
            'sheet_count':   len(sheets),
            'sheets':        sheets,
            'schedule_id':   get_id_value(vs.Id),
        })
    return sorted(records, key=lambda r: r['schedule_name'])
