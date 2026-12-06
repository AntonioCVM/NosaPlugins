# -*- coding: utf-8 -*-
"""
nosa_utils.couplers — mechanical couplers (T8.52, IStructE SMDSC 4th ed. App. D), no Revit: where the bars of a congested
column join end to end instead of lapping, and the 'E' written just before the mark of a bar with a special end
preparation, on the drawings and the schedules.
"""
from __future__ import absolute_import, division, print_function, unicode_literals

JOINT_ABOVE_SLAB_MM = 500.0       # coupled joint above the kicker: clear of the slab bars, easy to make
END_PREP = u'E'
FAMILY = u'NOSA Rebar Coupler'
SIZES_MM = (10, 12, 16, 20, 25, 32, 40)


def type_name(dia_mm):
    """The NOSA Rebar Coupler type for a bar size ('H20'), or None for a size it does not come in."""
    d = int(round(dia_mm))
    return u'H{}'.format(d) if d in SIZES_MM else None


def mark_with_end_prep(mark, prepared):
    """SMDSC 4th ed. App. D: 'E' just before the mark of a bar with a coupler; the plain mark otherwise."""
    mark = (mark or u'').strip()
    if prepared and mark and not mark.startswith(END_PREP):
        return END_PREP + mark
    if not prepared and mark.startswith(END_PREP):
        return mark[len(END_PREP):]
    return mark


def joints_mm(slab_tops_mm, kicker_mm=0.0, above_mm=JOINT_ABOVE_SLAB_MM):
    """Elevations of the coupled joints of a column, one above each slab top it crosses."""
    return [z + kicker_mm + above_mm for z in slab_tops_mm]


def butt_cuts(segments):
    """
    Lapped runs [(x0, x1)] of one bar turned into runs meeting end to end at the centre of each lap, for a coupler
    there: the joints stay where the laps were placed (a beam's in the central third of its span).
    """
    runs = [list(s) for s in segments]
    for prev, nxt in zip(runs, runs[1:]):
        if nxt[0] < prev[1]:
            joint = (nxt[0] + prev[1]) / 2.0
            prev[1] = nxt[0] = joint
    return [tuple(r) for r in runs]


def butt_joints(segments):
    """Where butt_cuts makes two runs meet: the centre of every lap."""
    return [(nxt[0] + prev[1]) / 2.0 for prev, nxt in zip(segments, segments[1:]) if nxt[0] < prev[1]]


def touching_ends(bars_a, bars_b, tol):
    """
    (end of a, end of b) where every bar of set a meets its bar of set b in one straight line, else None.
    A set is [((point0, inward0), (point1, inward1))] per bar position; inward is the unit direction from that
    end into the bar. Either end may meet either end: Revit does not keep the bars drawn in the same direction.
    """
    if not bars_a or len(bars_a) != len(bars_b):
        return None

    def meet(a, b):
        near = sum((p - q) ** 2 for p, q in zip(a[0], b[0])) <= tol * tol
        return near and sum(p * q for p, q in zip(a[1], b[1])) < -0.999

    for i in (1, 0):
        for j in (0, 1):
            if all(meet(a[i], b[j]) for a, b in zip(bars_a, bars_b)):
                return i, j
    return None


def butt_pieces(length_mm, stock_mm, step_mm=25.0):
    """
    Runs [(x0, x1)] of a bar too long for one stock length, meeting end to end for couplers: the fewest pieces,
    all but the last a whole step_mm and equal, none over the stock length.
    """
    import math
    if length_mm <= stock_mm + 1e-6:
        return [(0.0, length_mm)]
    n = int(math.ceil(length_mm / stock_mm - 1e-9))
    piece = step_mm * math.ceil(length_mm / n / step_mm)
    if piece > stock_mm:
        piece = step_mm * math.floor(stock_mm / step_mm)
    runs, x = [], 0.0
    while length_mm - x > piece + 1e-6:
        runs.append((x, x + piece))
        x += piece
    runs.append((x, length_mm))
    return runs


def has_coupler(rebar):
    """A bar (set) with a Revit Rebar Coupler at either end: its mark takes the 'E' (Revit, read-only)."""
    from Autodesk.Revit import DB
    for end in (0, 1):
        try:
            cid = rebar.GetCouplerId(end)
        except Exception:
            return False
        if cid is not None and cid != DB.ElementId.InvalidElementId:
            return True
    return False


def schedule_mark(rebar, mark):
    """The Schedule Mark a bar shows on its tags and bar schedule: its mark, after 'E' when it is coupled."""
    try:
        coupled = has_coupler(rebar)
    except Exception:
        coupled = False
    return mark_with_end_prep(mark, coupled)
