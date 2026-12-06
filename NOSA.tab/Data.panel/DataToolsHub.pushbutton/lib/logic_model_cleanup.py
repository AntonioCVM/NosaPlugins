# -*- coding: utf-8 -*-
"""
ModelCleanup Logic — find orphan views, unused families/types/templates,
CAD imports, unplaced rooms, and trivial warnings.
"""
from Autodesk.Revit import DB
from System.Collections.Generic import List
from nosa_utils.revit_helpers import get_id_value
from nosa_utils.revit_helpers import element_id_from_int
from nosa_utils.revit_helpers import element_name
from nosa_utils.collectors import (collect_view_templates, unplaced_views,
                                   used_view_template_ids)
import math
from nosa_utils.telemetry import log_swallowed, log_info
from nosa_utils import transactions as nosa_tx  # T8.1: no Revit failure dialogs
_LOG = u'DataToolsHub'



_ORPHAN_SKIP_TYPE_NAMES = ('Schedule', 'DrawingSheet', 'Legend',
                           'ProjectBrowser', 'SystemBrowser', 'Undefined')


def find_orphan_views(doc):
    """Views on no sheet whose deletion would not delete a placed view."""
    orphans = []
    stats = {}
    views = unplaced_views(doc, _ORPHAN_SKIP_TYPE_NAMES, stats=stats)
    if stats.get('protected'):
        log_info(_LOG, u'{} orphan view(s) hidden: deleting them would delete views placed '
                       u'on sheets.'.format(stats['protected']))
    for v in views:
        try:
            try:
                vname = v.Name or str(v.Id)
            except Exception:
                vname = str(v.Id)
            try:
                vtype = str(v.ViewType).split('.')[-1]
            except Exception:
                vtype = 'Unknown'
            orphans.append({'id': get_id_value(v.Id), 'name': vname, 'type': vtype})
        except Exception:
            log_swallowed(_LOG, u'find_orphan_views')
    return sorted(orphans, key=lambda x: x['type'] + x['name'])

def purge_orphan_views(doc, view_ids):
    """Delete orphan views by ElementId integers, only those still safe. Returns (deleted, failed)."""
    deleted = failed = 0
    wanted = set(int(vid) for vid in view_ids)
    safe = set(get_id_value(v.Id) for v in unplaced_views(
        doc, _ORPHAN_SKIP_TYPE_NAMES, only_ids=wanted))
    with nosa_tx.guard(DB.Transaction(doc, u"NOSA — ModelCleanup — Delete Orphan Views")) as t:
        t.Start()
        for vid in view_ids:
            if int(vid) not in safe:
                failed += 1
                log_info(_LOG, u'View {} not deleted: placed on a sheet or owns a placed '
                               u'view.'.format(vid))
                continue
            try:
                doc.Delete(List[DB.ElementId]([element_id_from_int(vid)]))
                deleted += 1
            except Exception:
                failed += 1
        t.Commit()
    return deleted, failed

# ── Unused family types ───────────────────────────────────────────────────────

def find_unused_families(doc):
    """Family symbols (types) with zero placed instances."""
    placed_type_ids = set()
    for el in DB.FilteredElementCollector(doc).WhereElementIsNotElementType().ToElements():
        try:
            tid = el.GetTypeId()
            if tid and tid != DB.ElementId.InvalidElementId:
                placed_type_ids.add(get_id_value(tid))
        except Exception:
            log_swallowed(_LOG, u'find_unused_families')
    unused = []
    for sym in DB.FilteredElementCollector(doc).OfClass(DB.FamilySymbol).ToElements():
        try:
            if get_id_value(sym.Id) not in placed_type_ids:
                try:
                    fam_name = sym.Family.Name if (hasattr(sym, 'Family') and sym.Family is not None) else '—'
                except Exception:
                    fam_name = '—'
                try:
                    type_name = element_name(sym) or '—'
                except Exception:
                    type_name = '—'
                try:
                    cat_name = sym.Category.Name if sym.Category else '—'
                except Exception:
                    cat_name = '—'
                unused.append({'id': get_id_value(sym.Id), 'family': fam_name,
                               'type': type_name, 'category': cat_name})
        except Exception:
            log_swallowed(_LOG, u'find_unused_families')
    return sorted(unused, key=lambda x: x['category'] + x['family'])

def purge_unused_families(doc, symbol_ids):
    """Delete family symbol (type) elements. Returns (deleted, failed)."""
    deleted = failed = 0
    with nosa_tx.guard(DB.Transaction(doc, u"NOSA — ModelCleanup — Delete Unused Family Types")) as t:
        t.Start()
        for sid in symbol_ids:
            try:
                doc.Delete(List[DB.ElementId]([element_id_from_int(sid)]))
                deleted += 1
            except Exception:
                failed += 1
        t.Commit()
    return deleted, failed

# ── Unused view templates ─────────────────────────────────────────────────────

def find_unused_view_templates(doc):
    """View templates assigned to no views."""
    used_tids = used_view_template_ids(doc)
    unused = []
    for v in collect_view_templates(doc):
        if get_id_value(v.Id) not in used_tids:
            unused.append({'id': get_id_value(v.Id), 'name': v.Name})
    return sorted(unused, key=lambda x: x['name'])

def purge_unused_templates(doc, template_ids):
    """Delete unused view templates. Returns (deleted, failed)."""
    deleted = failed = 0
    with nosa_tx.guard(DB.Transaction(doc, u"NOSA — ModelCleanup — Delete Unused Templates")) as t:
        t.Start()
        for tid in template_ids:
            try:
                doc.Delete(List[DB.ElementId]([element_id_from_int(tid)]))
                deleted += 1
            except Exception:
                failed += 1
        t.Commit()
    return deleted, failed

# ── CAD / DWG imports ─────────────────────────────────────────────────────────

def find_cad_imports(doc):
    """
    Returns imported (not linked) CAD/DWG files in the model.
    Each entry: {'id', 'name', 'view', 'is_linked'}
    """
    results = []
    for el in DB.FilteredElementCollector(doc).OfClass(DB.ImportInstance).ToElements():
        try:
            is_linked = el.IsLinked
            try:
                cat_name = el.Category.Name if el.Category else '—'
            except Exception:
                cat_name = '—'
            try:
                view = doc.GetElement(el.OwnerViewId)
                view_name = view.Name if view else 'Model (3D)'
            except Exception:
                view_name = '—'
            results.append({
                'id':        get_id_value(el.Id),
                'name':      cat_name,
                'view':      view_name,
                'is_linked': is_linked,
            })
        except Exception:
            log_swallowed(_LOG, u'find_cad_imports')
    return sorted(results, key=lambda x: (x['is_linked'], x['view'], x['name']))

def purge_cad_imports(doc, import_ids):
    """Delete CAD import instances. Returns (deleted, failed)."""
    deleted = failed = 0
    with nosa_tx.guard(DB.Transaction(doc, u"NOSA — ModelCleanup — Delete CAD Imports")) as t:
        t.Start()
        for iid in import_ids:
            try:
                doc.Delete(List[DB.ElementId]([element_id_from_int(iid)]))
                deleted += 1
            except Exception:
                failed += 1
        t.Commit()
    return deleted, failed

# ── Unplaced rooms ────────────────────────────────────────────────────────────

def find_unplaced_rooms(doc):
    """Rooms with area == 0 (unplaced or unbounded)."""
    results = []
    for el in DB.FilteredElementCollector(doc)\
                .OfCategory(DB.BuiltInCategory.OST_Rooms)\
                .WhereElementIsNotElementType()\
                .ToElements():
        try:
            room = el
            area = room.Area
            if area < 0.001:
                try:
                    name = room.get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString() or '—'
                except Exception:
                    name = '—'
                try:
                    number = room.get_Parameter(DB.BuiltInParameter.ROOM_NUMBER).AsString() or '—'
                except Exception:
                    number = '—'
                try:
                    level_p = room.get_Parameter(DB.BuiltInParameter.ROOM_LEVEL_ID)
                    if level_p:
                        lv = doc.GetElement(level_p.AsElementId())
                        level_name = lv.Name if lv else '—'
                    else:
                        level_name = '—'
                except Exception:
                    level_name = '—'
                results.append({'id': get_id_value(room.Id), 'name': name,
                                'number': number, 'level': level_name})
        except Exception:
            log_swallowed(_LOG, u'find_unplaced_rooms')
    return sorted(results, key=lambda x: (x['level'], x['number']))

def purge_unplaced_rooms(doc, room_ids):
    """Delete unplaced room elements. Returns (deleted, failed)."""
    deleted = failed = 0
    with nosa_tx.guard(DB.Transaction(doc, u"NOSA — ModelCleanup — Delete Unplaced Rooms")) as t:
        t.Start()
        for rid in room_ids:
            try:
                doc.Delete(List[DB.ElementId]([element_id_from_int(rid)]))
                deleted += 1
            except Exception:
                failed += 1
        t.Commit()
    return deleted, failed

# ── Trivial warnings ──────────────────────────────────────────────────────────

_TRIVIAL_KEYWORDS = ['room', 'space', 'area', 'coordination', 'linked', 'import', 'detail']

def find_trivial_warnings(doc):
    """Warnings that are unlikely to affect structural integrity."""
    trivial = []
    try:
        for w in doc.GetWarnings():
            desc = (w.GetDescriptionText() or '').lower()
            if any(kw in desc for kw in _TRIVIAL_KEYWORDS):
                trivial.append({'description': w.GetDescriptionText()[:160],
                                'elements': len(list(w.GetFailingElements()))})
    except Exception:
        log_swallowed(_LOG, u'find_trivial_warnings')
    return trivial

# ── Main ──────────────────────────────────────────────────────────────────────

def run_all(doc):
    orphans   = find_orphan_views(doc)
    families  = find_unused_families(doc)
    templates = find_unused_view_templates(doc)
    warnings  = find_trivial_warnings(doc)
    cad       = find_cad_imports(doc)
    rooms     = find_unplaced_rooms(doc)
    return {
        'orphan_views':       orphans,
        'unused_families':    families,
        'unused_templates':   templates,
        'trivial_warnings':   warnings,
        'cad_imports':        cad,
        'unplaced_rooms':     rooms,
        'summary': {
            'orphan_views':    len(orphans),
            'unused_families': len(families),
            'unused_templates':len(templates),
            'trivial_warnings':len(warnings),
            'cad_imports':     len(cad),
            'unplaced_rooms':  len(rooms),
        }
    }
