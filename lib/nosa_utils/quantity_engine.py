# -*- coding: utf-8 -*-
from Autodesk.Revit import DB
from nosa_utils.telemetry import log_swallowed
from nosa_utils.quantity_rules import steel_name_hint
from nosa_utils.structural_filters import is_structural_wall

_LOG = u'quantity_engine'
FT3_TO_M3 = 0.0283168
FT2_TO_M2 = 0.0929030
_STEEL_CLASSES = (u'metal', u'steel', u'acero')

__all__ = ['volume_m3', 'area_m2', 'is_steel', 'is_structural_wall', 'FT3_TO_M3', 'FT2_TO_M2']


def volume_m3(el):
    """Computed volume, or the sum of the element's solids when the parameter is missing or zero."""
    try:
        p = el.get_Parameter(DB.BuiltInParameter.HOST_VOLUME_COMPUTED)
        if p and p.HasValue and p.AsDouble() > 0:
            return p.AsDouble() * FT3_TO_M3
    except Exception:
        log_swallowed(_LOG, u'volume_m3')
    try:
        from nosa_utils.solids import total_volume
        value = total_volume(el)
        if value > 0:
            return value * FT3_TO_M3
    except Exception:
        log_swallowed(_LOG, u'volume_m3#solids')
    return 0.0


def area_m2(el):
    try:
        p = el.get_Parameter(DB.BuiltInParameter.HOST_AREA_COMPUTED)
        if p and p.HasValue and p.AsDouble() > 0:
            return p.AsDouble() * FT2_TO_M2
    except Exception:
        log_swallowed(_LOG, u'area_m2')
    return 0.0


def _material(doc, el):
    try:
        p = el.get_Parameter(DB.BuiltInParameter.STRUCTURAL_MATERIAL_PARAM)
        if p and p.HasValue and p.AsElementId() != DB.ElementId.InvalidElementId:
            mat = doc.GetElement(p.AsElementId())
            if mat is not None:
                return mat
    except Exception:
        log_swallowed(_LOG, u'_material')
    try:
        ids = list(el.GetMaterialIds(False)) if hasattr(el, 'GetMaterialIds') else []
        if ids:
            return doc.GetElement(ids[0])
    except Exception:
        log_swallowed(_LOG, u'_material#2')
    return None


def is_steel(doc, el):
    """Steel by structural material type, material class or material name: one rule for QA and the BOM."""
    declared_concrete = False
    try:
        if isinstance(el, DB.FamilyInstance):
            from Autodesk.Revit.DB.Structure import StructuralMaterialType
            if el.StructuralMaterialType == StructuralMaterialType.Steel:
                return True
            declared_concrete = el.StructuralMaterialType == StructuralMaterialType.Concrete
    except Exception:
        log_swallowed(_LOG, u'is_steel')
    mat = _material(doc, el)
    if mat is None:
        return False
    try:
        if any(k in (getattr(mat, 'MaterialClass', None) or u'').lower() for k in _STEEL_CLASSES):
            return True
        from nosa_utils.revit_helpers import element_name
        return (not declared_concrete) and steel_name_hint(element_name(mat))
    except Exception:
        log_swallowed(_LOG, u'is_steel#2')
        return False
