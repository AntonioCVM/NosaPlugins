# -*- coding: utf-8 -*-
"""
NOSA.RebarAutomate — mechanical couplers between bars that meet end to end (T8.52, IStructE SMDSC 4th ed. App. D), the rules
in nosa_utils.couplers: the NOSA Rebar Coupler family (content/couplers) loaded on first use, its type for the
bar size given that size, one Revit Rebar Coupler at every joint of two bars (sets included). In a transaction.
"""
import os

from Autodesk.Revit import DB
from Autodesk.Revit.DB import Structure as DBS

from nosa_utils import couplers
from nosa_utils.revit_helpers import element_name
from nosa_utils.telemetry import log_swallowed

_LOG = u'rebarautomate'
_MM_PER_FT = 304.8
FAMILY_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', 'content', 'couplers',
                                           u'NOSA Rebar Coupler.rfa'))


def coupler_type(doc, bar_type):
    """The NOSA Rebar Coupler type for bar_type's size, its bar sizes set to it and active; None if none fits."""
    dia = bar_type.BarNominalDiameter * _MM_PER_FT
    name = couplers.type_name(dia)
    if name is None:
        return None

    def find():
        for s in DB.FilteredElementCollector(doc).OfClass(DB.FamilySymbol).OfCategory(DB.BuiltInCategory.OST_Coupler):
            if s.FamilyName == couplers.FAMILY and element_name(s) == name:
                return s
        return None
    symbol = find()
    if symbol is None and os.path.isfile(FAMILY_FILE):
        doc.LoadFamily(FAMILY_FILE)
        symbol = find()
    if symbol is None:
        return None
    for bip in (DB.BuiltInParameter.COUPLER_MAIN_BAR_SIZE, DB.BuiltInParameter.COUPLER_COUPLED_BAR_SIZE):
        p = symbol.get_Parameter(bip)
        if p is not None and not p.IsReadOnly and p.AsElementId() != bar_type.Id:
            p.Set(bar_type.Id)
    if not symbol.IsActive:
        symbol.Activate()
    return symbol


def _ends(rebar):
    """Both ends of every bar of a set, as couplers.touching_ends takes them (points in feet)."""
    from Autodesk.Revit.DB.Structure import MultiplanarOption
    bars = []
    for i in range(rebar.NumberOfBarPositions):
        curves = list(rebar.GetTransformedCenterlineCurves(False, False, False,
                                                           MultiplanarOption.IncludeOnlyPlanarCurves, i))
        if not curves:
            return None
        p0, p1 = curves[0].GetEndPoint(0), curves[-1].GetEndPoint(1)
        d0 = curves[0].ComputeDerivatives(0.0, True).BasisX.Normalize()
        d1 = curves[-1].ComputeDerivatives(1.0, True).BasisX.Normalize().Negate()
        bars.append((((p0.X, p0.Y, p0.Z), (d0.X, d0.Y, d0.Z)), ((p1.X, p1.Y, p1.Z), (d1.X, d1.Y, d1.Z))))
    return bars


def couple(doc, rebars, tol_mm=1.0):
    """
    A coupler at every joint where two bars (or sets) of one size meet end to end in line. In a transaction.
    Returns ([coupler ids], [notes]); the ids only count once the transaction is committed (see surviving).
    """
    ends = []
    for r in rebars:
        try:
            e = _ends(r)
        except Exception:
            log_swallowed(_LOG, u'bar ends')
            e = None
        if e is not None:
            ends.append((r, e))
    made, notes, tol = [], [], tol_mm / _MM_PER_FT
    taken = set()
    for k, (first, first_bars) in enumerate(ends):
        for second, second_bars in ends[k + 1:]:
            if first.GetTypeId() != second.GetTypeId():
                continue
            joint = couplers.touching_ends(first_bars, second_bars, tol)
            if joint is None or (first.Id, joint[0]) in taken or (second.Id, joint[1]) in taken:
                continue
            ctype = coupler_type(doc, doc.GetElement(first.GetTypeId()))
            if ctype is None:
                notes.append(u'no NOSA Rebar Coupler for this bar size.')
                continue
            # IronPython returns the out RebarCouplerError with the coupler: (coupler, error)
            result = DBS.RebarCoupler.Create(doc, ctype.Id, DBS.RebarReinforcementData.Create(first.Id, joint[0]),
                                             DBS.RebarReinforcementData.Create(second.Id, joint[1]))
            coupler = result[0] if isinstance(result, tuple) else result
            if coupler is None:
                notes.append(u'coupler not made between bars {} and {}: {}'.format(
                    first.Id, second.Id, result[1] if isinstance(result, tuple) else u'?'))
                continue
            made.append(coupler.Id)
            taken.add((first.Id, joint[0]))
            taken.add((second.Id, joint[1]))
    return made, notes


def surviving(doc, coupler_ids):
    """The couplers still in the model: Revit may reject the whole transaction after Create succeeded."""
    return [i for i in coupler_ids if doc.GetElement(i) is not None]


def uncoupled(doc, rebars, joints, tol_mm=5.0):
    """The planned joint points (XYZ) where no bar end carries a coupler."""
    held = []
    for r in rebars:
        if doc.GetElement(r.Id) is None:
            continue
        for i, pair in enumerate(zip(*(_ends(r) or []))):
            coupler_id = r.GetCouplerId(i)
            if coupler_id != DB.ElementId.InvalidElementId and doc.GetElement(coupler_id) is not None:
                held.extend(point for point, _inward in pair)
    tol = tol_mm / _MM_PER_FT
    return [p for p in joints
            if not any((p.X - q[0]) ** 2 + (p.Y - q[1]) ** 2 + (p.Z - q[2]) ** 2 <= tol * tol for q in held)]


def couplers_or_laps(doc, name, values, errors, created_rebars, process):
    """
    process(values) creates one member's bars. With couplers asked for, it appends to values['_uncoupled'] any
    joint it could not couple; then everything it made is undone and it runs again lapped, so no bar is ever left
    cut end to end with neither coupler nor lap.
    """
    if not values.get('couplers'):
        return process(values)
    marks = len(errors), len(created_rebars)
    failed = []
    group = DB.TransactionGroup(doc, u'NOSA — Couplers')
    group.Start()
    try:
        process(dict(values, _uncoupled=failed))
    except Exception:
        group.RollBack()
        del created_rebars[marks[1]:]
        raise
    if not failed:
        group.Assimilate()
        return
    group.RollBack()
    del errors[marks[0]:]
    del created_rebars[marks[1]:]
    process(dict(values, couplers=False))
    errors.append(u'{}: COUPLERS NOT USED — {} joint(s) could not be coupled, so the bars are lapped '
                  u'instead.'.format(name, len(failed)))
