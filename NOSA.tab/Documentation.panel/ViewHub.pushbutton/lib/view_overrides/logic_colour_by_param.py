# -*- coding: utf-8 -*-
import os
import sys
from Autodesk.Revit import DB
import random
from nosa_utils.telemetry import log_swallowed
_LOG = u'viewoverrides'

_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)
from nosa_utils.revit_helpers import get_id_value, element_id_from_int
from nosa_utils.collectors import solid_fill_pattern

_PALETTE = [
    (220, 60,  60),  (255, 130,  0),  (255, 200,  0),  (50,  180, 80),
    (0,  160, 200),  (80,  100, 220), (160, 60,  200), (220, 60,  140),
    (0,  180, 180),  (140, 180, 40),  (200, 100, 50),  (100, 130, 200),
    (80,  160, 80),  (220, 140, 60),  (60,  100, 160), (180, 80,  80),
]


def _color(r, g, b):
    return DB.Color(r, g, b)


def get_categories_in_view(doc, view):
    cats = set()
    col = DB.FilteredElementCollector(doc, view.Id) \
            .WhereElementIsNotElementType() \
            .ToElements()
    for el in col:
        try:
            c = el.Category
            if c is not None:
                cats.add((get_id_value(c.Id), c.Name))
        except Exception:
            log_swallowed(_LOG, u'get_categories_in_view')
    return sorted(cats, key=lambda x: x[1])


def _key(doc, view, eid):
    return (doc.Title, get_id_value(view.Id), get_id_value(eid))


_ORIGINAL_OVERRIDES = {}   # (view id, element id) -> overrides before this tool coloured it


def get_instance_params_for_category(doc, view, category_id):
    """Return sorted list of parameter names available on elements in a category."""
    col = DB.FilteredElementCollector(doc, view.Id) \
            .OfCategoryId(element_id_from_int(category_id)) \
            .WhereElementIsNotElementType() \
            .ToElements()
    param_names = set()
    for el in list(col)[:20]:  # sample first 20
        for p in el.Parameters:
            try:
                if p.StorageType in (DB.StorageType.String, DB.StorageType.Integer,
                                     DB.StorageType.Double):
                    param_names.add(p.Definition.Name)
            except Exception:
                log_swallowed(_LOG, u'get_instance_params_for_category')
    return sorted(param_names)


def get_param_value_str(el, param_name):
    p = el.LookupParameter(param_name)
    if p is None or not p.HasValue:
        return u'<no value>'
    st = p.StorageType
    if st == DB.StorageType.String:
        v = p.AsString()
        return v if v else u'<empty>'
    if st == DB.StorageType.Integer:
        return str(p.AsInteger())
    if st == DB.StorageType.Double:
        return u'{:.2f}'.format(p.AsDouble())
    return u'<unknown>'


def collect_values_for_param(doc, view, category_id, param_name):
    col = DB.FilteredElementCollector(doc, view.Id) \
            .OfCategoryId(element_id_from_int(category_id)) \
            .WhereElementIsNotElementType() \
            .ToElements()
    value_map = {}  # value_str -> [element_ids]
    for el in col:
        v = get_param_value_str(el, param_name)
        if v not in value_map:
            value_map[v] = []
        value_map[v].append(el.Id)
    return value_map


def apply_overrides(doc, view, value_map, color_assignments):
    """Apply solid fill colour overrides per value group. Returns (ok, cleared)."""
    ok = 0
    for ids in value_map.values():          # remember what the elements looked like before we colour them
        for eid in ids:
            key = _key(doc, view, eid)
            if key not in _ORIGINAL_OVERRIDES:
                _ORIGINAL_OVERRIDES[key] = view.GetElementOverrides(eid)

    solid_fill = []     # looked up once, on first use, instead of one collector per value
    for val_str, ids in value_map.items():
        rgb = color_assignments.get(val_str)
        if rgb is None:
            continue
        r, g, b = rgb
        col = _color(r, g, b)
        if not solid_fill:
            solid_fill.append(_get_solid_fill_pattern_id(doc))
        for eid in ids:
            ogs = view.GetElementOverrides(eid)
            ogs.SetProjectionLineColor(col)
            ogs.SetSurfaceForegroundPatternColor(col)
            ogs.SetSurfaceForegroundPatternVisible(True)
            if solid_fill and solid_fill[0]:
                ogs.SetSurfaceForegroundPatternId(solid_fill[0])
            view.SetElementOverrides(eid, ogs)
            ok += 1
    return ok


def _get_solid_fill_pattern_id(doc):
    fp = solid_fill_pattern(doc, log_key=_LOG, log_where=u'_get_solid_fill_pattern_id')
    return fp.Id if fp is not None else None


def clear_overrides(doc, view, value_map=None):
    """Put back what every element this window coloured in the view looked like; others are left alone."""
    prefix = (doc.Title, get_id_value(view.Id))
    for key in [k for k in _ORIGINAL_OVERRIDES if k[:2] == prefix]:
        eid = element_id_from_int(key[2])
        try:
            view.SetElementOverrides(eid, _ORIGINAL_OVERRIDES.pop(key))
        except Exception:
            log_swallowed(_LOG, u'clear_overrides')
            _ORIGINAL_OVERRIDES.pop(key, None)


def assign_colors(values):
    """Assign a palette colour (r,g,b) to each unique value string."""
    result = {}
    palette = list(_PALETTE)
    for i, v in enumerate(sorted(values)):
        result[v] = palette[i % len(palette)]
    return result
