# -*- coding: utf-8 -*-
"""
TemplateGuard Logic — View & Sheet Compliance Checks
Checks views/sheets against configurable NOSA rules (rules.json).
"""
import os
import re
from Autodesk.Revit import DB
from nosa_utils.json_io import read_json
from nosa_utils.revit_helpers import get_id_value
from nosa_utils.collectors import collect_views, has_view_template
from nosa_utils.telemetry import log_swallowed
_LOG = u'viewtemplatemanager'
_RULES_FILE = os.path.join(os.path.dirname(__file__), 'rules.json')

_DEFAULT_RULES = {
    "allowed_scales": [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 1250, 2500],
    "scale_exempt_view_types": ["DraftingView"],
    "sheet_number_pattern": r"^(?:[A-Z]{1,3}[-_]?)?\d{2,5}$",   # NOSA numbers sheets 4501, others S-101
    "sheet_name_min_length": 3,
    "required_view_types_with_template": ["FloorPlan","CeilingPlan","EngineeringPlan","Section","Elevation","Detail"],
    "allowed_detail_levels": {
        "FloorPlan": ["Medium","Fine"],
        "EngineeringPlan": ["Medium","Fine"],
        "Section":   ["Medium","Fine"],
        "Elevation": ["Medium","Fine"],
        "Detail":    ["Fine"],
    },
    "require_crop_on_sheet_views": True,
    "crop_exempt_view_types": ["DraftingView", "Legend", "Schedule", "DrawingSheet"],
    "flag_manual_overrides": True,
}

_SEVERITY_LABELS = {
    "no_template":        "High",
    "wrong_scale":        "Medium",
    "sheet_naming":       "Medium",
    "manual_overrides":   "Low",
    "crop_missing":       "Medium",
    "wrong_detail_level": "Low",
}

_RULE_LABELS = {
    "no_template":        "View without template",
    "wrong_scale":        "Non-standard scale",
    "sheet_naming":       "Sheet number/name convention",
    "manual_overrides":   "Manual graphic overrides",
    "crop_missing":       "Crop region not active",
    "wrong_detail_level": "Incorrect detail level",
}

# ─────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────

def load_rules():
    try:
        if os.path.exists(_RULES_FILE):
            merged = _DEFAULT_RULES.copy()
            merged.update(read_json(_RULES_FILE))
            return merged
    except Exception:
        log_swallowed(_LOG, u'load_rules')
    return _DEFAULT_RULES.copy()




def _view_type_name(view):
    try:
        return str(view.ViewType).replace('ViewType.', '')
    except Exception:
        log_swallowed(_LOG, u'_view_type_name')
        return 'Unknown'


def _collect_views(doc):
    return [
        v for v in collect_views(doc, exclude_types=(
            DB.ViewType.Schedule,
            DB.ViewType.DrawingSheet,
            DB.ViewType.Legend,
            DB.ViewType.Undefined,
        ))
        if hasattr(v, 'ViewType')
    ]


def _collect_sheets(doc):
    return list(
        DB.FilteredElementCollector(doc)
          .OfClass(DB.ViewSheet)
          .ToElements()
    )


def _get_scale(view):
    try:
        p = view.get_Parameter(DB.BuiltInParameter.VIEW_SCALE)
        if p: return p.AsInteger()
        return view.Scale
    except Exception:
        log_swallowed(_LOG, u'_get_scale')
        return None


def _detail_level_name(view):
    try:
        dl = view.DetailLevel
        return str(dl).split('.')[-1]  # 'Fine' / 'Medium' / 'Coarse'
    except Exception:
        log_swallowed(_LOG, u'_detail_level_name')
        return None


def _template_controls(view, bip):
    """True when the view's template governs this parameter: the template is what to check, not each view."""
    try:
        tid = view.ViewTemplateId
        if tid is None or tid == DB.ElementId.InvalidElementId:
            return False
        template = view.Document.GetElement(tid)
        pid = DB.ElementId(bip)
        return pid in list(template.GetTemplateParameterIds()) and             pid not in list(template.GetNonControlledTemplateParameterIds())
    except Exception:
        return False


def _has_manual_overrides(view):
    """True if view has any graphic overrides applied (simplified check)."""
    try:
        cats = view.Document.Settings.Categories
        for cat in cats:
            try:
                ov = view.GetCategoryOverrides(cat.Id)
                if ov and not ov.IsEmpty():
                    return True
            except Exception:
                log_swallowed(_LOG, u'_has_manual_overrides')
        return False
    except Exception:
        log_swallowed(_LOG, u'_has_manual_overrides#2')
        return False


# ─────────────────────────────────────────────────
# Individual checks
# ─────────────────────────────────────────────────

def check_views_without_template(doc, rules):
    required_types = rules.get('required_view_types_with_template', [])
    sheets = _sheet_numbers_by_view(doc)
    issues = []
    for v in _collect_views(doc):
        vtype = _view_type_name(v)
        if vtype not in required_types:
            continue
        try:
            if not has_view_template(v):
                issues.append({
                    'id':    get_id_value(v.Id),
                    'sheet': _sheet_for_view(sheets, v),
                    'view':  v.Name,
                    'type':  vtype,
                    'rule':  'no_template',
                    'detail': 'No template assigned',
                })
        except Exception:
            log_swallowed(_LOG, u'check_views_without_template')
    return issues


def check_wrong_scale(doc, rules):
    allowed = rules.get('allowed_scales', [])
    sheets = _sheet_numbers_by_view(doc)
    exempt = set(rules.get('scale_exempt_view_types', []))
    issues = []
    for v in _collect_views(doc):
        if _view_type_name(v) in exempt:
            continue
        scale = _get_scale(v)
        if scale and allowed and scale not in allowed:
            issues.append({
                'id':    get_id_value(v.Id),
                'sheet': _sheet_for_view(sheets, v),
                'view':  v.Name,
                'type':  _view_type_name(v),
                'rule':  'wrong_scale',
                'detail': 'Scale 1:{} not in allowed list'.format(scale),
            })
    return issues


def check_sheet_naming(doc, rules):
    pattern     = rules.get('sheet_number_pattern', '')
    min_len     = rules.get('sheet_name_min_length', 4)
    issues = []
    for s in _collect_sheets(doc):
        try:
            num  = s.SheetNumber or ''
            name = s.Name or ''
            detail_parts = []
            if pattern and not re.match(pattern, num):
                detail_parts.append("Number '{}' does not match pattern".format(num))
            if min_len and len(name.strip()) < min_len:
                detail_parts.append("Name too short ({} chars)".format(len(name.strip())))
            if detail_parts:
                issues.append({
                    'id':    get_id_value(s.Id),
                    'sheet': num,
                    'view':  name,
                    'type':  'DrawingSheet',
                    'rule':  'sheet_naming',
                    'detail': '; '.join(detail_parts),
                })
        except Exception:
            log_swallowed(_LOG, u'check_sheet_naming')
    return issues


def check_viewport_overrides(doc, rules):
    if not rules.get('flag_manual_overrides', True):
        return []
    sheets = _sheet_numbers_by_view(doc)
    issues = []
    for v in _collect_views(doc):
        try:
            if _template_controls(v, DB.BuiltInParameter.VIS_GRAPHICS_MODEL):
                continue
            if _has_manual_overrides(v):
                issues.append({
                    'id':    get_id_value(v.Id),
                    'sheet': _sheet_for_view(sheets, v),
                    'view':  v.Name,
                    'type':  _view_type_name(v),
                    'rule':  'manual_overrides',
                    'detail': 'View has manual graphic overrides',
                })
        except Exception:
            log_swallowed(_LOG, u'check_viewport_overrides')
    return issues


def check_crop_region(doc, rules):
    if not rules.get('require_crop_on_sheet_views', True):
        return []
    sheets = _sheet_numbers_by_view(doc)
    issues = []
    exempt = set(rules.get('crop_exempt_view_types', []))
    for v in _collect_views(doc):
        if get_id_value(v.Id) not in sheets or _view_type_name(v) in exempt:
            continue
        try:
            if not v.CropBoxActive:
                issues.append({
                    'id':    get_id_value(v.Id),
                    'sheet': _sheet_for_view(sheets, v),
                    'view':  v.Name,
                    'type':  _view_type_name(v),
                    'rule':  'crop_missing',
                    'detail': 'View on sheet has no active crop region',
                })
        except Exception:
            log_swallowed(_LOG, u'check_crop_region')
    return issues


def check_detail_level(doc, rules):
    allowed_map = rules.get('allowed_detail_levels', {})
    sheets = _sheet_numbers_by_view(doc)
    issues = []
    for v in _collect_views(doc):
        vtype = _view_type_name(v)
        allowed = allowed_map.get(vtype)
        if not allowed or _template_controls(v, DB.BuiltInParameter.VIEW_DETAIL_LEVEL):
            continue
        dl = _detail_level_name(v)
        if dl and dl not in allowed:
            issues.append({
                'id':    get_id_value(v.Id),
                'sheet': _sheet_for_view(sheets, v),
                'view':  v.Name,
                'type':  vtype,
                'rule':  'wrong_detail_level',
                'detail': 'Detail level {} not in {}'.format(dl, allowed),
            })
    return issues


def _sheet_numbers_by_view(doc):
    """{view id: number of the sheet the view is placed on}."""
    numbers = {}
    for sheet in _collect_sheets(doc):
        try:
            for view_id in sheet.GetAllPlacedViews():
                numbers[get_id_value(view_id)] = sheet.SheetNumber
        except Exception:
            log_swallowed(_LOG, u'_sheet_numbers_by_view')
    return numbers


def _sheet_for_view(sheets, view):
    """Sheet number of a placed view, else '—'."""
    return sheets.get(get_id_value(view.Id), u'—')


# ─────────────────────────────────────────────────
# Main entry
# ─────────────────────────────────────────────────

def run_all_checks(doc, active_checks=None):
    rules = load_rules()
    all_keys = {'no_template','wrong_scale','sheet_naming',
                'manual_overrides','crop_missing','wrong_detail_level'}
    active = active_checks or all_keys

    results = {}
    if 'no_template'     in active: results['no_template']     = check_views_without_template(doc, rules)
    if 'wrong_scale'     in active: results['wrong_scale']     = check_wrong_scale(doc, rules)
    if 'sheet_naming'    in active: results['sheet_naming']    = check_sheet_naming(doc, rules)
    if 'manual_overrides'in active: results['manual_overrides']= check_viewport_overrides(doc, rules)
    if 'crop_missing'    in active: results['crop_missing']    = check_crop_region(doc, rules)
    if 'wrong_detail_level'in active: results['wrong_detail_level']= check_detail_level(doc, rules)

    # Flatten into single list for table
    all_issues = []
    for key, issues in results.items():
        for issue in issues:
            all_issues.append({
                'key':      key,
                'label':    _RULE_LABELS.get(key, key),
                'severity': _SEVERITY_LABELS.get(key, 'Low'),
                'sheet':    issue.get('sheet', '—'),
                'view':     issue.get('view', ''),
                'type':     issue.get('type', ''),
                'detail':   issue.get('detail', ''),
                'id':       issue.get('id'),
            })

    # Sort: High first, then alphabetically
    _sev_order = {'High': 0, 'Medium': 1, 'Low': 2}
    all_issues.sort(key=lambda x: (_sev_order.get(x['severity'], 9), x['sheet']))

    counts = {k: len(v) for k, v in results.items()}
    return {
        'issues': all_issues,
        'counts': counts,
        'total':  len(all_issues),
        'rules':  rules,
    }
