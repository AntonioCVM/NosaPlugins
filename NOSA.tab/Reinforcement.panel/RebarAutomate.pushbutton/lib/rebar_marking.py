# -*- coding: utf-8 -*-
"""
NOSA.RebarAutomate — bar marking (BS 8666:2020).

Identical bars (diameter, shape code, outer dimensions, hooks, cut length) share one
plain sequential mark per partition — 01, 02 ... — reused across batches. A varying
set keeps one mark; its lengths are told apart in the schedule and the BVBS file by
lower-case letter suffixes (05a, 05b ... z, aa, ab; SMDSC 4th ed. 4.5.1), in Revit's own sequence. Host ids never enter the mark.
"""
from __future__ import absolute_import, print_function, unicode_literals
import sys, os
from nosa_utils.telemetry import log_swallowed
_LOG = u'rebarautomate'

_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:
    sys.path.insert(0, _here)
_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

from nosa_utils import compat, shared_params, standards
from nosa_utils.compat import text_type

from nosa_utils.unit_conversion import FT_TO_MM as _FT_TO_MM


# BUG FIX (2026-09-01) — every call site in this file called
# shared_params.read/write as (doc, rebar_id, name[, value]), but the
# real signatures are read(elem, guid_or_name, default=None) and
# write(elem, guid_or_name, value) — an ELEMENT first, no `doc` at all.
# `read(doc, id, name)` silently bound `doc` to `elem` (wrong) and the
# field name to `default` (wrong) without raising — read calls never
# actually worked, just returned wrong values with no visible error.
# `write(doc, id, name, value)` — 4 args against a 3-arg signature —
# raised outright: "Marking failed: write() takes exactly 3 arguments
# (4 given)" on every single batch run, live-reported, aborting F3
# marking entirely (NOSA_Rebar_Mark/Number/Layer/Total_Length never
# actually got stamped). These two thin wrappers keep every call site
# in this file at its existing (doc, rebar_id, name[, value]) shape —
# only replacing shared_params.read(/write( with _read(/_write( below —
# while routing to the real element-first API underneath.
def _read(doc, rebar_id, name, default=None):
    elem = doc.GetElement(rebar_id)
    if elem is None:
        return default
    return shared_params.read(elem, name, default)


def _write(doc, rebar_id, name, value):
    elem = doc.GetElement(rebar_id)
    if elem is None:
        return False
    return shared_params.write(elem, name, value)


def _round_to_tolerance(value_mm, tolerance_mm):
    """Redondea value_mm al múltiplo más cercano de tolerance_mm."""
    if tolerance_mm <= 0:
        return value_mm
    return round(value_mm / tolerance_mm) * tolerance_mm


def bbs_length_mm(value_mm, step_mm=25):
    """
    The length the bar schedule gives a bar: its real length up to the next 25 (BS 8666; the template BBS rounds the
    unrounded length, 4600.3 -> 4625). One mark is one BBS row, so bars share a mark only when this agrees (4-storey
    test 2026-10-25: 4600 and 4601 mm shared mark 04 and scheduled 4600 and 4625).
    """
    import math
    return int(math.ceil((value_mm - 1e-3) / float(step_mm)) * step_mm)


def _parse_shape_params(shape_params_str, tolerance_mm):
    """
    Parsea NOSA_Rebar_Shape_Params (formato: "A=2000;B=300;C=150;R=50")
    y devuelve tuple de valores redondeados a tolerance_mm.
    """
    if not shape_params_str or not isinstance(shape_params_str, text_type):
        return ()
    
    params = {}
    for pair in shape_params_str.split(';'):
        pair = pair.strip()
        if '=' in pair:
            key, val = pair.split('=', 1)
            try:
                params[key.strip()] = float(val.strip())
            except ValueError:
                continue
    
    # Ordenar por clave alfabética y redondear
    sorted_keys = sorted(params.keys())
    return tuple(_round_to_tolerance(params[k], tolerance_mm) for k in sorted_keys)


# Revit numbers varying-set bars a..z, aa, ab ... with every letter (checked live 2026-10-07):
# the Excel BBS, BVBS and the tag's (a to h) follow it so all three agree with Revit's BBS
_SUFFIX_LETTERS = u'abcdefghijklmnopqrstuvwxyz'


def variant_suffix(index):
    """Letter suffix of the index-th bar length of a varying set: a..z, then aa, ab ..."""
    n = index + 1
    out = u''
    while n > 0:
        n, r = divmod(n - 1, len(_SUFFIX_LETTERS))
        out = _SUFFIX_LETTERS[r] + out
    return out


def listed_bars(variants, quantity):
    """
    Rows the BBS gives a set: one per bar when its lengths vary (Revit letters every bar, a twice-used length
    too: S3 01a..01ag for 33 bars of 17 lengths, 2026-10-24 audit), one otherwise.
    """
    return max(quantity, variants) if variants > 1 else 1


def suffix_range(variants):
    """Label text after the mark of a varying set, '(a to h)' (SMDSC 4th ed. 4.5.1); '' for one length."""
    if variants < 2:
        return u''
    return u'({} to {})'.format(variant_suffix(0), variant_suffix(variants - 1))


def mark_number(mark):
    """Sequential number of a bar mark ('05', '05b' -> 5); 0 when there is none."""
    digits = u''
    for ch in (mark or u''):
        if not ch.isdigit():
            break
        digits += ch
    return int(digits) if digits else 0


def format_mark(number):
    """BS 8666 bar mark: a plain sequential number, 01, 02 ... 100."""
    return u'{:02d}'.format(int(number))


def _bar_diameter_mm(doc, rebar):
    try:
        bar_type = doc.GetElement(rebar.GetTypeId())
        try:
            return bar_type.BarNominalDiameter * _FT_TO_MM
        except AttributeError:
            return bar_type.BarModelDiameter * _FT_TO_MM
    except Exception:
        return 0.0


def _partition(rebar):
    from Autodesk.Revit import DB  # Lazy import
    try:
        return rebar.get_Parameter(DB.BuiltInParameter.NUMBER_PARTITION_PARAM).AsString() or u''
    except Exception:
        return u''


def _variant_count(doc, rebar):
    """How many different bars (shape or length) this Rebar element holds; > 1 is a varying set."""
    import rebar_bending
    bars = rebar_bending.bar_variants(rebar, _bar_diameter_mm(doc, rebar))
    return len(set(rebar_bending.variant_key(geometry, length) for geometry, length in bars))


def _is_varying(doc, rebar):
    """True if the bars of this Rebar element differ in shape or length (a varying set)."""
    return _variant_count(doc, rebar) > 1


def _dedup_key(doc, rebar, tolerance_mm, is_varying):
    """
    Identical bars share a mark (BS 8666): same diameter, shape code, outer dimensions,
    hooks and cut length. A varying set is unique: it keeps one mark of its own.
    """
    rid = rebar.Id
    if is_varying:
        from nosa_utils.revit_helpers import get_id_value
        return ('varying', get_id_value(rid))
    import rebar_bending
    unit_length_mm = rebar_bending.unit_cut_length_mm(rebar)
    try:
        # the bar length the BBS reads (a set's TotalLength is rounded by Revit: 4600 and 4601 mm read alike)
        from Autodesk.Revit.DB import BuiltInParameter  # Lazy import
        native = rebar.get_Parameter(BuiltInParameter.REBAR_ELEM_LENGTH)
        if native is not None and native.HasValue and native.AsDouble() > 0 and not rebar.IsRebarFreeForm():
            unit_length_mm = native.AsDouble() * 304.8
    except Exception:  # nosa-lint: disable=NOSA006 - no native length: the cut length applies
        pass
    return (int(round(_bar_diameter_mm(doc, rebar))),
            _read(doc, rid, "NOSA_Rebar_Shape_Code") or "99",
            _parse_shape_params(_read(doc, rid, "NOSA_Rebar_Shape_Params") or "", tolerance_mm),
            _read(doc, rid, "NOSA_Rebar_Start_Hook_Type") or "",
            _read(doc, rid, "NOSA_Rebar_End_Hook_Type") or "",
            bbs_length_mm(unit_length_mm))


def _existing_marks(doc, exclude_ids, partition, tolerance_mm):
    """Marks already given in this partition: ({dedup key: number}, highest number)."""
    from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory  # Lazy import
    from nosa_utils.revit_helpers import get_id_value
    numbers = {}
    highest = 0
    collector = FilteredElementCollector(doc).OfCategory(
        BuiltInCategory.OST_Rebar).WhereElementIsNotElementType()
    for rebar in collector:
        if get_id_value(rebar.Id) in exclude_ids or _partition(rebar) != partition:
            continue
        if not _read(doc, rebar.Id, "NOSA_Rebar_Batch_Id"):
            continue
        number = mark_number(_read(doc, rebar.Id, "NOSA_Rebar_Mark"))
        if number <= 0:
            continue
        highest = max(highest, number)
        varying = _read(doc, rebar.Id, "NOSA_Rebar_Is_Variable") in (1, u'1')
        numbers.setdefault(_dedup_key(doc, rebar, tolerance_mm, varying), number)
    return numbers, highest


def deduplicate_and_mark(doc, rebars, ctx):
    """
    BS 8666 marking (T4.2, user decision 2026-09-30): identical bars share one sequential
    number per partition (01, 02 ...), reused across batches; host ids never enter the mark.
    Stamps NOSA_Rebar_Mark / _Number / _Is_Variable, the native Schedule Mark (what the tag
    shows; the native Mark would raise duplicate-Mark warnings) and the native Partition.
    """
    from Autodesk.Revit import DB  # Lazy import
    from nosa_utils.revit_helpers import get_id_value
    std = ctx.get("standard")
    marking_cfg = std.get("marking", {}) if std else {}
    tolerance_mm = marking_cfg.get("dedup_tolerance_mm", 5.0)
    partition = (ctx.get("mark_prefix") or u'').strip()
    drawing_known = ctx.get("drawing_known")

    elements = [doc.GetElement(rid) for rid in rebars]
    elements = [e for e in elements if e is not None]
    if drawing_known is not None:
        known, highest = dict(drawing_known), max(list(drawing_known.values()) or [0])
    else:
        known, highest = _existing_marks(
            doc, set(get_id_value(e.Id) for e in elements), partition, tolerance_mm)

    clusters = {}
    varying_ids = set()
    suffixes = {}
    for rebar in elements:
        variants = _variant_count(doc, rebar)
        varying = variants > 1
        suffixes[get_id_value(rebar.Id)] = suffix_range(listed_bars(variants, rebar.Quantity))
        if varying:
            varying_ids.add(get_id_value(rebar.Id))
        clusters.setdefault(_dedup_key(doc, rebar, tolerance_mm, varying), []).append(rebar)

    def cluster_order(item):
        key, members = item
        first = members[0]
        params = _read(doc, first.Id, "NOSA_Rebar_Shape_Params") or ""
        a_mm = 0.0
        if 'A=' in params:
            try:
                a_mm = float(params.split('A=')[1].split(';')[0])
            except (IndexError, ValueError):
                log_swallowed(_LOG, u'cluster_order')
        return (-_bar_diameter_mm(doc, first), _read(doc, first.Id, "NOSA_Rebar_Shape_Code") or "99",
                -a_mm, get_id_value(first.Id))

    next_number = highest + 1
    total_bars = 0
    largest_cluster = 0
    reused = 0
    for key, members in sorted(clusters.items(), key=cluster_order):
        number = known.get(key)
        if number is None:
            number = next_number
            next_number += 1
            known[key] = number
        else:
            reused += 1
        mark = format_mark(number)
        total_bars += len(members)
        largest_cluster = max(largest_cluster, len(members))
        for pos_idx, rebar in enumerate(members, start=1):
            _write(doc, rebar.Id, "NOSA_Rebar_Mark", mark)
            _write(doc, rebar.Id, "NOSA_Rebar_Number", number)
            _write(doc, rebar.Id, "NOSA_Rebar_Position_In_Host", pos_idx)
            _write(doc, rebar.Id, "NOSA_Rebar_Is_Variable",
                   1 if get_id_value(rebar.Id) in varying_ids else 0)
            # NOSA Rebar Tag 1.1.0 prints it right after the mark: 8H20-01(a to h)-150
            _write(doc, rebar.Id, "NOSA_Rebar_Mark_Suffix", suffixes.get(get_id_value(rebar.Id), u''))
            from nosa_utils import couplers
            # SMDSC 4th ed. App. D: 'E' just before the mark of a coupled bar (T8.52)
            stamps = [(DB.BuiltInParameter.REBAR_ELEM_SCHEDULE_MARK, couplers.schedule_mark(rebar, mark))]
            if drawing_known is None:            # a drawing's numbering keeps each bar's member (Partition)
                stamps.append((DB.BuiltInParameter.NUMBER_PARTITION_PARAM, partition))
            for bip, value in stamps:
                try:
                    param = rebar.get_Parameter(bip)
                    if param is not None and not param.IsReadOnly:
                        param.Set(value)
                except Exception:
                    log_swallowed(_LOG, u'deduplicate_and_mark')

    return {
        "total_positions": len(clusters),
        "total_bars": total_bars,
        "largest_cluster": largest_cluster,
        "reused_marks": reused,
        "varying_sets": len(varying_ids),
    }


def compute_total_length_mm(rebar):
    """
    Calcula longitud total de 'rebar' en mm (incluyendo tramos rectos + ganchos), redondeada.
    Usa Rebar.TotalLength (en pies internos) * FT_TO_MM.
    """
    if not rebar:
        return 0.0
    
    try:
        total_length_ft = rebar.TotalLength
        return round(total_length_ft * _FT_TO_MM, 1)
    except Exception:
        return 0.0


def assign_layers_and_lengths(doc, rebars, ctx):
    """
    Post-proceso: para cada barra en 'rebars' (ElementIds):
    - Si NOSA_Rebar_Layer está vacío, asigna "uncategorized"
    - Calcula y sella NOSA_Rebar_Total_Length
    """
    for rebar_id in rebars:
        layer = _read(doc, rebar_id, "NOSA_Rebar_Layer")
        if not layer or not isinstance(layer, text_type) or layer.strip() == "":
            _write(doc, rebar_id, "NOSA_Rebar_Layer", "uncategorized")
        
        rebar = doc.GetElement(rebar_id)
        if rebar:
            total_length = compute_total_length_mm(rebar)
            _write(doc, rebar_id, "NOSA_Rebar_Total_Length", total_length)


def locked_by_others(doc, rebar_ids, status_of=None):
    """
    The ids among rebar_ids that cannot be edited now in a workshared model (checked out by another user, or in a
    workset they own): writing their marks would fail the whole renumbering. status_of(id) -> True for a locked bar,
    for tests. Empty for a model that is not workshared.
    """
    if status_of is None:
        if not doc.IsWorkshared:
            return set()
        from Autodesk.Revit import DB  # Lazy import
        from nosa_utils.revit_helpers import get_id_value
        table, by_workset = doc.GetWorksetTable(), {}

        def status_of(rid):
            try:
                if DB.WorksharingUtils.GetCheckoutStatus(doc, rid) == DB.CheckoutStatus.OwnedByOtherUser:
                    return True
                wid = doc.GetElement(rid).WorksetId
                key = get_id_value(wid)
                if key not in by_workset:                       # one lookup per workset, not per bar
                    ws = table.GetWorkset(wid)
                    by_workset[key] = not ws.IsEditable and ws.Owner not in (u'', doc.Application.Username)
                return by_workset[key]
            except Exception:  # nosa-lint: disable=NOSA006 - a bar whose status cannot be read is tried, as before
                return False
    return set(rid for rid in rebar_ids if status_of(rid))


def renumber_drawing(doc, rebar_ids, ctx=None, keep=False):
    """
    SMDSC 4th ed. 4.5.1 (user decision 2026-10-11): marks are unique per drawing. The bars detailed on one
    drawing are numbered 01 upwards together, identical bars of different members sharing one mark;
    each bar keeps its member (Partition). Finalized bars keep their marks and the others avoid them; with keep
    (T12.9, an update of the drawing) every bar already marked keeps its mark and only new bars are numbered.
    """
    from nosa_utils import drawing_update
    ctx = dict(ctx or {})
    tolerance_mm = ((ctx.get("standard") or {}).get("marking", {}) or {}).get("dedup_tolerance_mm", 5.0)
    known, todo, marked = {}, [], []
    rebar_ids = [rid for rid in rebar_ids if _read(doc, rid, "NOSA_Rebar_Batch_Id")]
    others = locked_by_others(doc, rebar_ids)
    for rid in rebar_ids:
        finalized = (_read(doc, rid, "NOSA_Rebar_Finalized") in (1, u'1')) or rid in others   # locked bars keep their marks
        if finalized or keep:
            number = mark_number(_read(doc, rid, "NOSA_Rebar_Mark"))
            varying = _read(doc, rid, "NOSA_Rebar_Is_Variable") in (1, u'1')
            key = _dedup_key(doc, doc.GetElement(rid), tolerance_mm, varying)
            if finalized:
                if number > 0:
                    known.setdefault(key, number)
                continue
            marked.append((rid, number, key))
            continue
        todo.append(rid)
    if marked:
        kept, renew = drawing_update.keep_marks(marked)
        for key, number in kept.items():
            known.setdefault(key, number)
        todo.extend(renew)
    if not todo:
        return {"total_positions": 0, "total_bars": 0, "largest_cluster": 0, "locked_by_others": len(others)}
    ctx["drawing_known"] = known
    result = deduplicate_and_mark(doc, todo, ctx)
    result["locked_by_others"] = len(others)
    return result


def renumber_partition(doc, ctx):
    """Renumber every non-finalized NOSA bar of the partition; finalized bars keep their marks."""
    from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory  # Lazy import
    partition = (ctx.get("mark_prefix") or u'').strip()
    rebars = []
    collector = FilteredElementCollector(doc).OfCategory(
        BuiltInCategory.OST_Rebar).WhereElementIsNotElementType()
    for rebar in collector:
        if not _read(doc, rebar.Id, "NOSA_Rebar_Batch_Id"):
            continue
        if _read(doc, rebar.Id, "NOSA_Rebar_Finalized") in (1, u'1'):
            continue
        current = _partition(rebar)
        if current and current != partition:
            continue
        rebars.append(rebar.Id)
    others = locked_by_others(doc, rebars)
    rebars = [r for r in rebars if r not in others]       # their marks stay and the others avoid them
    if not rebars:
        return {"total_positions": 0, "total_bars": 0, "largest_cluster": 0, "locked_by_others": len(others)}
    assign_layers_and_lengths(doc, rebars, ctx)
    result = deduplicate_and_mark(doc, rebars, ctx)
    result["locked_by_others"] = len(others)
    return result
