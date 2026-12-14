# -*- coding: utf-8 -*-
from nosa_utils.telemetry import log_swallowed

_LOG = u'structural_filters'


def is_structural_wall(el):
    """A wall whose Structural Usage is set; architectural partitions are not quantified."""
    from Autodesk.Revit import DB
    try:
        p = el.get_Parameter(DB.BuiltInParameter.WALL_STRUCTURAL_SIGNIFICANT)
        return True if p is None else p.AsInteger() == 1
    except Exception:
        log_swallowed(_LOG, u'is_structural_wall')
        return True   # cannot tell: keep it rather than drop quantities
