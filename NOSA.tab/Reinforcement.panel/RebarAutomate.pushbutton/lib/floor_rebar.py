# -*- coding: utf-8 -*-
"""
NOSA.RebarAutomate — Floor/Slab Rebar (Phase 2, refactored 2.2, hardened 2.3)
============================================================================

Category module for structural floor slabs (OST_Floors). Loads
rebar_engine.py, footing_rebar.py and slab_topology.py in isolation via
nosa_utils.bootstrap.load_module (unique aliases), matching this
extension's established sys.modules isolation convention.

PHASE 2.2 — REAL TOPOLOGY, NOT A BOUNDING BOX (background)
------------------------------------------------------------------
Replaced host.get_BoundingBox(None)-only positioning with real face
topology (slab_topology.py) — outer boundary + large interior openings
extracted from Face.GetEdgesAsCurveLoops, scanline-clipped per row —
fixing bars generated outside the concrete at irregular edges, bars
running through large openings, and unsplit bars exceeding stock
length.

PHASE 2.3 — PRODUCTION HARDENING (this revision)
------------------------------------------------------------------
Live testing of 2.2 found four more blockers:

  1. UI/preview — handled entirely in ui.xaml/ui.py/rebar_preview.py,
     not this module.

  2. MRA / Rebar Sets: 2.2 made EVERY clipped segment an individual
     Rebar element — correct geometry, but thousands of bars on a real
     floor, none groupable for Multi-Rebar Annotation or fast
     schedules. Fixed here by GROUPING: for each scan direction, rows
     are compared row-to-row: a maximal run of CONSECUTIVE rows whose
     clipped interval list is IDENTICAL (same count, same bounds
     within a small tolerance — i.e. a genuinely rectangular sub-zone,
     the common case away from any hole/chamfer) becomes ONE Rebar Set
     per interval slot, propagated across the run via the same
     create_rebar_set/SetLayoutAsMaximumSpacing mechanism already
     proven for footings. Only rows that DON'T fit into any such
     run — the genuinely irregular transition rows near a chamfer or a
     hole's non-axis-aligned edge — fall back to individual bars, a
     small fraction of a normal floor's total bar count, not all of
     it.

     NOT IMPLEMENTED: the brief also suggested Rebar.CreateFreeFormRebar
     for the irregular remainder specifically, on the theory that it
     produces "a single variable-length Rebar Set compatible with
     MRA". This module deliberately does NOT call that API. Free Form
     Rebar in the Revit Structure API is built for genuinely complex
     3D-swept rebar shapes; nothing in this project has ever exercised
     it, and there is no verified evidence it represents "several
     straight bars of different lengths, grouped for MRA" the way the
     brief assumes. Guessing at an entirely new, never-tested API
     surface risked burning a live-test cycle on a call that might not
     even compile. The individual-bar fallback below is the same
     proven create_from_curves path every other bar in this plugin
     already uses — safe, if not MRA-grouped, for that small remainder.

  3. Cover violation: 2.2's `material_intervals(..., inset_mm=...)`
     only ever insets along the SCAN AXIS, which under-covers a bar
     near a diagonal/chamfered edge. Fixed by actually offsetting the
     polygons themselves BEFORE clipping —
     slab_topology.offset_polygon_mm shrinks the outer boundary inward
     by the real cover and grows every large hole outward by it — see
     that function's own docstring. The residual inset_mm passed to
     material_intervals is now only half the bar's OWN diameter (the
     small centreline-to-outer-face distance), not the full cover.

  4. Perimeter closure U-bars protruding in narrow zones: a fixed
     40x-diameter leg length can exceed half the available material
     width between two nearby edges (a narrow strip between two holes,
     or between a hole and the outer edge), making the two opposing
     legs collide and poke out of the concrete. A CLOSED LINK (a
     StirrupTie-style closed rectangular tie spanning bottom-to-top at
     that narrow interval) replaces the two U-bars entirely wherever
     they wouldn't both fit — exactly as one stirrup replaces two
     colliding hooks in a narrow rib. See PHASE 3.1 below for how "wide
     enough" is now decided.

PHASE 3.1 — REGRESSION-CRITICAL FIXES: leg length is now BINARY, and
every closure-U-bar/hooked-leg coordinate is rounded before use
------------------------------------------------------------------
Two live-test bugs, found together, share one root cause and one fix:

  a. LAP-SPLICE MINIMUM (was silently violated): the item-4 fix above
     originally read as "dynamic leg length — min(40x diameter,
     available_width/2 - cover)" — i.e. whenever an interval was wide
     enough to avoid the CLOSED LINK fallback but not wide enough for
     two full 40x-diameter legs plus a cover gap between their tips,
     the leg length was silently SHRUNK below the normative minimum
     (down to as little as 1mm, per the old `max(leg_mm, 1.0)` floor).
     A U-bar leg shorter than 40x its own diameter does not anchor
     into the opposite mat as a real lap splice requires.

  b. "SHAPE 00" (generic) INSTEAD OF "SHAPE 21" (U-bar): Revit's
     RebarShapeMatch has to fit a bend radius into each leg; a leg
     shrunk down near that old 1mm floor is nowhere near long enough
     for that, so the shape recognizer gives up and the bar is created
     as an unrecognized generic shape instead of the normative U-bar.

  FIX for both: `_closure_treatments` no longer has a middle,
  "shrunk-leg" outcome at all. It is now a strict BINARY choice per
  interval — either BOTH legs get the full, code-derived
  `nominal_leg_mm` (always >= 40x diameter, always long enough for a
  normal bend radius), or the interval is judged too narrow for that
  and gets a CLOSED LINK instead. "Too narrow" is now measured
  explicitly against `2 * nominal_leg_mm + gap_cover_mm` — i.e. both
  full legs AND a clear cover gap between their facing tips have to
  fit — instead of only checking that after the fact via capping.
  DO NOT reintroduce a `min(nominal_leg_mm, ...)`-style cap here: any
  future change to this interval-width threshold must keep leg_mm
  either exactly `nominal_leg_mm` or absent (link), never a computed
  fraction of it.

  c. Floating-point drift feeding the same shape-match failure: even
     with (a)/(b) fixed, a curve endpoint computed from
     slab_topology's scanline/offset math can land a few ULPs off an
     otherwise-exact mm value (e.g. 1499.999999999997 instead of
     1500.0), which is enough for two segments in the same chain that
     are SUPPOSED to be exactly perpendicular/coincident to fail
     RebarShapeMatch's tolerance. Fixed by rounding every row/edge/lo/
     hi mm coordinate through the new `_round_mm()` helper immediately
     before it is used to build a DB.XYZ/DB.Line — see that function's
     own docstring. Any NEW curve-construction helper added to this
     module (main-grid bars, closure U-bars, or otherwise) must round
     its mm inputs the same way before building points, or this bug
     class can resurface for that helper specifically.

Everything above uses the SAME Z-layering (B1/B2/T1/T2), full-depth-leg,
and stock-length-splitting logic already built in earlier phases —
these phases change WHERE reinforcement is grouped, how narrow zones
are handled, and how leg-length/coordinates are computed, not the
underlying cover/Z/hook conventions.
"""
import math
import os
from nosa_utils.telemetry import log_info as _log_info

_HERE = os.path.dirname(os.path.abspath(__file__))
re_engine = None
footing_rebar_mod = None
slab_topology = None

# PHASE 3.5.5 item 2 — explicit .NET exception type for
# _build_edge_ubars's per-edge except clause, on top of Python's own
# Exception, per an explicit request to guarantee a .NET-side failure
# (e.g. Autodesk.Revit.Exceptions.ArgumentException from
# DB.Line.CreateBound) is caught just as reliably as a Python-side one
# — even though IronPython's CLR interop already unifies the two
# hierarchies under plain `Exception` in practice. Guarded: `System`
# is always resolvable inside Revit/pyRevit, but this module is also
# loaded standalone by this project's own mocked test suite outside
# any .NET runtime, where it must stay None rather than fail to import.
try:
    import System
except Exception:
    System = None
_EDGE_EXCEPTION_TYPES = (Exception,) if System is None else (Exception, System.Exception)


def _ensure_engine():
    global re_engine
    if re_engine is None:
        # PHASE F0 — migrated from imp.load_source to
        # nosa_utils.bootstrap.load_module (tries importlib first,
        # falls back to imp). Registered name unchanged.
        from nosa_utils.bootstrap import load_module
        re_engine = load_module('re_engine', os.path.join(_HERE, 'rebar_engine.py'))
    return re_engine


def _ensure_footing_rebar():
    global footing_rebar_mod
    if footing_rebar_mod is None:
        from nosa_utils.bootstrap import load_module
        footing_rebar_mod = load_module(
            'footing_rebar_mod', os.path.join(_HERE, 'footing_rebar.py'))
    return footing_rebar_mod


def _ensure_topology():
    global slab_topology
    if slab_topology is None:
        from nosa_utils.bootstrap import load_module
        slab_topology = load_module(
            'slab_topology', os.path.join(_HERE, 'slab_topology.py'))
    return slab_topology


_MM_PER_FT = 304.8

# mm-coordinate rounding grain applied immediately before any curve
# endpoint is built (PHASE 3.1 item 3 — "Shape 00" fix, see
# _round_mm's own docstring below).
_COORD_ROUND_NDIGITS = 6

# PHASE 3.5.9 (2026-09-02, round 5, explicit user request) — for a small
# hole (e.g. 500x500mm), the user's own structural judgement is that each
# edge should carry AT LEAST this many closure U-bars, even if that means
# a tighter corner margin than the "same spacing as the main perimeter"
# rule (F7.14/F7.15) would otherwise allow — see
# _hole_min_bar_positions's own docstring in _build_edge_ubars.
_HOLE_MIN_BARS = 3

# BUG FIX (2026-09-01, confirmed live: "The minimum length of rebar
# shape is 25 mm", floor generation aborted with NO reinforcement
# created at all): Revit's own Rebar/RebarShape API enforces a hard
# 25mm minimum segment length, separate from DB.Line.CreateBound's own
# much smaller tolerance — a Line this short is perfectly valid, a
# Rebar built from it is not. A non-rectangular floor boundary (a
# notch, an angled corner, a hole close to the edge) can produce a
# material interval this thin from real topology; _build_direction_bars
# only ever filtered narrow intervals when Perimeter Closure U-Bars was
# active (narrow_threshold_mm), so with that checkbox off a genuinely
# tiny interval reached DB.Line.CreateBound/Rebar.CreateFromCurves
# unfiltered and the exception aborted the WHOLE floor before anything
# was created. This floor is a real, non-rectangular example (~11%
# less area than its own bounding box).
_MIN_REBAR_SEGMENT_MM = 26.0


def _round_mm(value_mm):
    """
    PHASE 3.1 item 3 fix ("Shape 00" U-bars): round a coordinate, in
    mm, to a fixed, tiny grain (1e-6 mm — far finer than any real
    tolerance, purely to kill floating-point noise) immediately before
    it is used to build a DB.XYZ/DB.Line endpoint.

    Why this exists: coordinates that feed the perimeter closure
    U-bars and the main-grid hooked legs originate from
    slab_topology's scanline clipping and polygon-offset arithmetic
    (line-line intersections, offset-normal math) — operations that
    can leave a value that is CONCEPTUALLY exact (e.g. "this edge is
    at Y=1500.0mm") sitting a few ULPs off (1499.999999999997). Two
    curves in the same chain that both reference "the same" edge but
    arrived at it through slightly different arithmetic paths can then
    end up not-quite-coincident or not-quite-perpendicular by a
    sub-micron amount — invisible to a human, but enough for Revit's
    internal RebarShapeMatch (used to recognise a curve chain as a
    normative shape, e.g. Shape 21/U-bar) to reject the chain and fall
    back to a generic "Shape 00". Rounding every coordinate to a
    common, tiny grain right before curve construction guarantees any
    two endpoints that are SUPPOSED to coincide (or any two segments
    that are SUPPOSED to be perpendicular) actually do/are, in exact
    floating-point terms, without affecting real-world accuracy by
    anything a tape measure could register.
    """
    return round(value_mm, _COORD_ROUND_NDIGITS)


# PHASE 3.5.1 item 2 — same epsilon convention as
# column_rebar._AXIS_CLAMP_EPSILON_MM, duplicated here (not imported)
# so this module stays self-contained per its own established pattern.
_Z_CLAMP_EPSILON_MM = 2.0
_Z_CLAMP_EPSILON_FT = _Z_CLAMP_EPSILON_MM / _MM_PER_FT


def _solid_z_extent_ft(solid):
    """
    Same contract as column_rebar._solid_z_extent_ft — duplicated here
    (not imported) so this module stays self-contained; see that
    module's copy for the full derivation/edge-case notes. Returns
    (min_z_ft, max_z_ft) read from the solid's own Edges, or None if
    `solid` is None or exposes no usable Edges (e.g. a mocked/test
    solid) — callers fall back to their existing face-derived Z in
    that case, unchanged from pre-3.5.1 behaviour.
    """
    if solid is None:
        return None
    try:
        edges = solid.Edges
    except Exception:
        return None
    z_values = []
    try:
        for edge in edges:
            try:
                curve = edge.AsCurve()
            except Exception:
                continue
            if curve is None:
                continue
            try:
                p0, p1 = curve.GetEndPoint(0), curve.GetEndPoint(1)
            except Exception:
                continue
            z_values.append(p0.Z)
            z_values.append(p1.Z)
    except Exception:
        return None
    if not z_values:
        return None
    return min(z_values), max(z_values)


def _clamp_z_to_solid_ft(z_ft, z_extent_ft):
    """
    PHASE 3.5.1 item 2 fix — live floor U-bars kept throwing
    Rebar.CreateFromCurves "Internal Error" (reported x54 on one real
    floor): the B1/B2/T1/T2 Z values below were computed purely from
    Face.origin.Z (a single evaluated point per face, per this
    module's own flat-face SCOPE assumption) with no check against the
    floor's REAL solid — if the floor's actual geometry pinches
    thinner than that single evaluated point implies anywhere along
    its own boundary (a shape-edited slab, a non-uniform thickened
    region, or a face whose evaluation point isn't perfectly
    representative of the whole plate), every curve built from that Z
    silently assumed a thickness that wasn't there.

    Clamps `z_ft` to lie strictly inside `z_extent_ft` (the real
    solid's own Min/Max Z, from _solid_z_extent_ft), inset by
    _Z_CLAMP_EPSILON_FT for the same floating-point-boundary reason as
    column_rebar.get_column_axis's identical clamp. Falls straight
    through unchanged if z_extent_ft or z_ft is None (solid unreadable
    — matches this module's pre-3.5.1 behaviour exactly, including
    every existing mocked test, since a mock Solid exposes no .Edges).
    """
    if z_extent_ft is None or z_ft is None:
        return z_ft
    lo_ft, hi_ft = z_extent_ft
    lo_clamped = lo_ft + _Z_CLAMP_EPSILON_FT
    hi_clamped = hi_ft - _Z_CLAMP_EPSILON_FT
    if hi_clamped <= lo_clamped:
        lo_clamped, hi_clamped = lo_ft, hi_ft
    return min(max(z_ft, lo_clamped), hi_clamped)


# ══════════════════════════════════════════════════════════════════════════
# Run grouping — the shared "identical consecutive rows -> one Set" engine
# ══════════════════════════════════════════════════════════════════════════

def _group_uniform_runs(rows_with_data, equal_fn):
    """
    `rows_with_data`: list of (row_mm, data). Returns a list of runs —
    each a list of (row_mm, data) — split wherever equal_fn(data_i,
    data_{i-1}) is False. A run of length >= 2 means every row in it
    shares the identical `data` (per equal_fn), and so can become ONE
    Rebar Set spanning that run instead of N individual bars.
    """
    if not rows_with_data:
        return []
    runs = [[rows_with_data[0]]]
    for item in rows_with_data[1:]:
        if equal_fn(item[1], runs[-1][-1][1]):
            runs[-1].append(item)
        else:
            runs.append([item])
    return runs


def _intervals_equal(a, b, tol=0.5):
    if len(a) != len(b):
        return False
    return all(abs(a[i][0] - b[i][0]) < tol and abs(a[i][1] - b[i][1]) < tol for i in range(len(a)))


def _warn_if_outside_bbox(x_mm, y_mm, xmin_mm, xmax_mm, ymin_mm, ymax_mm, label, tol=1.0):
    """
    PHASE 2.5 item 3 — a direct diagnostic requested against the
    "protruding bars" report: any generated bar endpoint that falls
    outside the floor's own (already cover-offset) boundary bounding
    box prints a console warning naming exactly which point and by how
    much. With slab_topology.offset_polygon_mm's own bbox clamp (see
    that function) this should never actually fire for a correctly
    clipped bar — it exists to surface the FIRST sign of a regression
    here rather than let one ship silently.
    """
    if (x_mm < xmin_mm - tol or x_mm > xmax_mm + tol or
            y_mm < ymin_mm - tol or y_mm > ymax_mm + tol):
        _log_info(u'rebarautomate', u'WARNING [floor_rebar]: {} endpoint ({:.1f}, {:.1f}) falls outside '
              u'the floor\'s own boundary bounding box ([{:.1f}, {:.1f}] x '
              u'[{:.1f}, {:.1f}]) — geometry may be protruding.'.format(
                  label, x_mm, y_mm, xmin_mm, xmax_mm, ymin_mm, ymax_mm))


# ══════════════════════════════════════════════════════════════════════════
# Main grid
# ══════════════════════════════════════════════════════════════════════════

SNAP_CLEARANCE_MM = 10.0   # Revit pulls a bar end lying closer than this onto the cover
STAGGERED_PCT_LAPPED = 50.0
STAGGER_FACTOR = 1.3   # lap centres 1.3 l0 apart: never "in the same section" (EC2 8.7.2(3))


def exact_spaced_mm(lo, hi, spacing):
    """
    Mat rows exactly `spacing` apart, centred between lo and hi (the leftover shared by both
    edges), so the label reads the nominal spacing (user decision 2026-10-01).
    """
    span = hi - lo
    if span <= 0 or spacing <= 0:
        return []
    gaps = int(math.floor(span / spacing + 1e-9))
    if gaps == 0:
        return [(lo + hi) / 2.0]
    start = lo + (span - gaps * spacing) / 2.0
    return [start + k * spacing for k in range(gaps + 1)]


def trim_to_step_mm(lo_mm, hi_mm, step_mm=25.0):
    """
    Shorten a bar span equally at both ends to a whole number of step_mm, so the scheduled
    A and the cut length agree (BS 8666 lengths in 25 mm steps; the ends only gain cover).
    """
    import math
    length = hi_mm - lo_mm
    if length < step_mm:
        return lo_mm, hi_mm
    trim = (length - math.floor(length / step_mm + 1e-9) * step_mm) / 2.0
    if 1e-6 < trim < SNAP_CLEARANCE_MM:
        # Revit pulls an end this close back onto the cover, undoing the trim
        trim += step_mm / 2.0
    return lo_mm + trim, hi_mm - trim


def _finalize_bar_pieces(engine, footing_mod, line, max_stock_length_mm, lap_length_mm,
                          use_legs, leg_length_mm, leg_direction, first_length_mm=None):
    """
    One clipped, straight bar segment -> a list of curve chains: split
    into stock-length pieces (with normative lap splices) if needed,
    and — only at a piece's TRUE original end, never at an internal
    lap-splice cut — a full-depth U-bar leg via footing_rebar.add_end_hooks,
    if use_legs.
    """
    segments = engine.split_rebar_by_stock_length(line, max_stock_length_mm, lap_length_mm,
                                                  first_length_mm=first_length_mm)
    chains = []
    for seg in segments:
        at_start = use_legs and not seg.has_start_lap
        at_end = use_legs and not seg.has_end_lap
        if at_start or at_end:
            chain = footing_mod.add_end_hooks(seg.curve, leg_length_mm, leg_direction,
                                               at_start=at_start, at_end=at_end)
        else:
            chain = [seg.curve]
        chains.append(chain)
    return chains


def _direction_axis_frame(DB, own_axis, perp_inset_mm, xmin_mm, xmax_mm, ymin_mm, ymax_mm):
    """Row range, bar direction and propagation reference for one main-grid direction."""
    if own_axis == 'x':
        row_lo, row_hi = ymin_mm + perp_inset_mm, ymax_mm - perp_inset_mm
        bar_direction = DB.XYZ(1.0, 0.0, 0.0)
        propagation_reference = DB.XYZ(0.0, 1.0, 0.0)
    else:
        row_lo, row_hi = xmin_mm + perp_inset_mm, xmax_mm - perp_inset_mm
        bar_direction = DB.XYZ(0.0, 1.0, 0.0)
        propagation_reference = DB.XYZ(1.0, 0.0, 0.0)
    return row_lo, row_hi, bar_direction, propagation_reference


def _direction_lap_lengths(footing_mod, own_dia_mm, std, good_bond, stagger_laps, max_stock_length_mm):
    """Lap length and staggered first-piece length for one main-grid direction."""
    # PHASE F2.5 — main-mat bar lap/anchorage for stock-length splicing;
    # std=None reproduces exactly the pre-F2.5 default multiplier.
    # Stock-length splices are a lap, not an anchorage; every row is cut at the
    # same section, so 100 % lapped until splices are staggered.
    # Staggered laps (T4.8, EC2 8.7.2(3)): every other row moves its laps 1.3 l0 along, so
    # at most half the bars are lapped at any section -> alpha6 for 50 % (1.4, not 1.5).
    # Optional since 2026-10-05 (user decision): without staggering every lap of the mat is in
    # one section, 100 % lapped (alpha6 = 1.5, EC2 Table 8.3).
    lap_length_mm = footing_mod.default_lap_mm(own_dia_mm, std=std, good_bond=good_bond,
                                               pct_lapped=STAGGERED_PCT_LAPPED if stagger_laps else 100.0)
    stagger_first_mm = 25.0 * math.floor((max_stock_length_mm - STAGGER_FACTOR * lap_length_mm) / 25.0)
    return lap_length_mm, stagger_first_mm


def _direction_plane_normal(engine, bar_direction, propagation_reference):
    """Bar plane normal that propagates a direction's Rebar Sets into the floor."""
    # PHASE 2.6 FIX ("flying bars") — bar_direction x global-Z has a
    # FIXED rotational handedness (see
    # rebar_engine.compute_vertical_hook_plane_normal's own Phase 5.6
    # note): it only agrees with ONE of the two perpendicular
    # directions' "propagate INTO the floor" sign, sending the whole
    # Rebar Set for the other direction backwards — entirely outside
    # the slab, parallel to the edge it should have started from. This
    # was fixed once already for footings (Phase 5.6) by passing
    # propagation_reference; that fix never carried over here because
    # this function used to build individual bars only, where the sign
    # didn't matter — Phase 2.3 reintroduced Rebar Sets for uniform
    # runs without restoring it.
    normal = engine.compute_vertical_hook_plane_normal(
        bar_direction, propagation_reference=propagation_reference)
    return normal


def _direction_row_intervals(topo, outer, large_holes, rows_mm, own_axis, own_inset_mm, min_bar_mm,
                             narrow_threshold_mm):
    """Filtered material intervals per row and the count dropped as shorter than anchorage."""
    dropped_short = 0
    rows_with_ivs = []
    for row in rows_mm:
        ivs = topo.material_intervals(outer, large_holes, row, axis=own_axis, inset_mm=own_inset_mm)
        kept = [iv for iv in ivs if (iv[1] - iv[0]) >= min_bar_mm]
        dropped_short += len(ivs) - len(kept)
        ivs = kept
        # BUG FIX — ALWAYS drop an interval Revit's own Rebar API could
        # never build a shape from, not just when Perimeter Closure
        # U-Bars is on (that check is a SEPARATE, usually-larger
        # threshold for "this narrow zone gets a closed link instead of
        # a redundant main bar" — see this function's own docstring —
        # and was the ONLY filter applied before this fix, so with that
        # checkbox off a genuinely tiny interval from irregular
        # topology reached DB.Line.CreateBound/Rebar.CreateFromCurves
        # unfiltered and aborted the whole floor. See _MIN_REBAR_
        # SEGMENT_MM's own module-level comment.
        ivs = [iv for iv in ivs if (iv[1] - iv[0]) >= _MIN_REBAR_SEGMENT_MM]
        if narrow_threshold_mm is not None:
            ivs = [iv for iv in ivs if (iv[1] - iv[0]) >= narrow_threshold_mm]
        rows_with_ivs.append((row, ivs))
    return rows_with_ivs, dropped_short


def _direction_bar_line(DB, own_axis, own_z_ft, xmin_mm, xmax_mm, ymin_mm, ymax_mm, row, lo_mm, hi_mm):
    """Trimmed, rounded main-bar line for one row interval, warning if outside the bbox."""
    lo_mm, hi_mm = trim_to_step_mm(lo_mm, hi_mm)
    row = _round_mm(row)
    lo_mm = _round_mm(lo_mm)
    hi_mm = _round_mm(hi_mm)
    if own_axis == 'x':
        x0_mm, y0_mm, x1_mm, y1_mm = lo_mm, row, hi_mm, row
    else:
        x0_mm, y0_mm, x1_mm, y1_mm = row, lo_mm, row, hi_mm
    _warn_if_outside_bbox(x0_mm, y0_mm, xmin_mm, xmax_mm, ymin_mm, ymax_mm,
                           'along_{} main bar'.format(own_axis))
    _warn_if_outside_bbox(x1_mm, y1_mm, xmin_mm, xmax_mm, ymin_mm, ymax_mm,
                           'along_{} main bar'.format(own_axis))
    p0 = DB.XYZ(x0_mm / _MM_PER_FT, y0_mm / _MM_PER_FT, own_z_ft)
    p1 = DB.XYZ(x1_mm / _MM_PER_FT, y1_mm / _MM_PER_FT, own_z_ft)
    return DB.Line.CreateBound(p0, p1)


def _direction_single_row_bars(run, make_line, first_mm, pieces, normal, bars):
    """Individual bars for a run of one row, appended to `bars`."""
    first_row, ivs = run[0]
    for (lo_mm, hi_mm) in ivs:
        line = make_line(first_row, lo_mm, hi_mm)
        for chain in pieces(line, first_mm(first_row)):
            bars.append({'curves': chain, 'normal': normal})


def _direction_emit_groups(run, groups, per_row_chains, normal, sets, bars):
    """One Rebar Set per piece slot for each row group; single-row groups become bars."""
    for group in groups:
        if not group:
            continue
        if len(group) == 1:
            for chain in per_row_chains[group[0]]:
                bars.append({'curves': chain, 'normal': normal})
            continue
        rows = [run[r][0] for r in group]
        for k in range(len(per_row_chains[group[0]])):
            materialized = [{'curves': per_row_chains[r][k], 'normal': normal} for r in group]
            sets.append({'curves': per_row_chains[group[0]][k], 'normal': normal,
                         'array_length_mm': abs(rows[-1] - rows[0]),
                         'spacing_mm': abs(rows[1] - rows[0]) + 0.01,  # no extra bar from rounding
                         'materialized_bars': materialized})


def _direction_run_sets(run, row_index, make_line, first_mm, pieces, normal, sets, bars):
    """Rebar Sets (or fallback bars) for a uniform run of two or more rows."""
    ivs = run[0][1]
    for (lo_mm, hi_mm) in ivs:
        # Materialize EVERY row's own chain for this interval slot
        # (Phase 2.5 item 2) — a Rebar Set's own
        # SetLayoutAsMaximumSpacing propagation is not guaranteed
        # to succeed for every shape (see rebar_engine.py's own
        # confidence notes); ui.py's creation step needs the FULL
        # per-row geometry on hand so a failed Set can be rebuilt
        # via create_freeform_group instead of silently staying a
        # single un-propagated bar ("zero loose bars", per the
        # brief). Since every row in a uniform run shares the
        # identical (lo_mm, hi_mm), the split-piece COUNT and lap
        # pattern is identical too — only the row coordinate
        # differs — so each piece slot k lines up 1:1 across rows.
        per_row_chains = [
            pieces(make_line(row, lo_mm, hi_mm), first_mm(row))
            for row, _ in run
        ]
        if all(len(chains) == 1 for chains in per_row_chains):
            groups = [list(range(len(run)))]
        else:
            # staggered rows differ from their neighbours: one Set per row parity
            groups = [[r for r in range(len(run)) if row_index[run[r][0]] % 2 == parity]
                      for parity in (0, 1)]
        _direction_emit_groups(run, groups, per_row_chains, normal, sets, bars)


def _direction_short_notes(dropped_short, own_dia_mm, own_axis, min_bar_mm):
    """User note for bars dropped as shorter than their anchorage length."""
    notes = []
    if dropped_short:
        notes.append(u'{} H{:.0f} bar(s) along {} shorter than their anchorage length ({:.0f} mm) left '
                     u'out in an acute corner; check the corner needs no trimming bars.'.format(
                         dropped_short, float(own_dia_mm), own_axis.upper(), float(min_bar_mm)))
    return notes


def _build_direction_bars(topo, footing_mod, engine, DB, outer, large_holes, own_axis,
                           own_dia_mm, perp_dia_mm, row_spacing_mm,
                           xmin_mm, xmax_mm, ymin_mm, ymax_mm, own_z_ft,
                           max_stock_length_mm, use_legs, leg_length_mm, leg_direction,
                           narrow_threshold_mm=None, std=None, good_bond=True, stagger_laps=False):
    """
    Every bar for ONE main-grid direction ('x' = along_x/Layer 1,
    running in X, one row per Y; 'y' = along_y/Layer 2, running in Y,
    one row per X) — real cover already baked into `outer`/`large_holes`
    (the caller passes the already-offset polygons; see
    build_floor_reinforcement), residual inset here is only half the
    bar's own diameter. Consecutive rows sharing an identical clipped
    interval list are grouped into ONE Rebar Set per interval slot;
    everything else falls back to individual bars — see module
    docstring's Phase 2.3 item 2.

    Args:
        narrow_threshold_mm (float or None): PHASE 2.4 item 3 — if
                             given, any clipped interval narrower than
                             this is skipped entirely (no main bar
                             generated for it at all). Set by the
                             caller to the SAME 2x-nominal-leg
                             threshold the perimeter closure U-bars use
                             on this axis, and ONLY when closure U-bars
                             are active: a zone this narrow is exactly
                             the kind of rib _build_edge_ubars' own
                             material-containment check (Phase 3.5)
                             falls back to a closed link for — a
                             separate straight main bar in that same
                             sliver would just be redundant clutter,
                             reported live as "basura" inside the
                             closed link.

    Returns:
        {'sets': [{'curves','normal','array_length_mm','spacing_mm'}],
         'bars': [{'curves','normal'}]}
    """
    from nosa_utils import standards
    max_stock_length_mm = standards.bar_stock_length_mm(own_dia_mm, max_stock_length_mm)   # SMDSC 4th ed. 4.2.4
    own_inset_mm = own_dia_mm / 2.0
    perp_inset_mm = perp_dia_mm / 2.0
    row_lo, row_hi, bar_direction, propagation_reference = _direction_axis_frame(
        DB, own_axis, perp_inset_mm, xmin_mm, xmax_mm, ymin_mm, ymax_mm)
    rows_mm = exact_spaced_mm(row_lo, row_hi, row_spacing_mm)
    lap_length_mm, stagger_first_mm = _direction_lap_lengths(
        footing_mod, own_dia_mm, std, good_bond, stagger_laps, max_stock_length_mm)
    normal = _direction_plane_normal(engine, bar_direction, propagation_reference)

    # A bar shorter than its anchorage length cannot develop its stress: in the acute corner of a
    # skewed edge it is left out and reported (user decision 2026-10-07).
    min_bar_mm = footing_mod.default_anchorage_length_mm(own_dia_mm, std=std, good_bond=good_bond)
    rows_with_ivs, dropped_short = _direction_row_intervals(
        topo, outer, large_holes, rows_mm, own_axis, own_inset_mm, min_bar_mm, narrow_threshold_mm)

    def _make_line(row, lo_mm, hi_mm):
        return _direction_bar_line(DB, own_axis, own_z_ft, xmin_mm, xmax_mm, ymin_mm, ymax_mm,
                                   row, lo_mm, hi_mm)

    row_index = dict((row, k) for k, (row, _) in enumerate(rows_with_ivs))

    def _first_mm(row):
        return stagger_first_mm if (stagger_laps and row_index[row] % 2) else None

    def _pieces(line, first_length_mm):
        return _finalize_bar_pieces(engine, footing_mod, line, max_stock_length_mm,
                                    lap_length_mm, use_legs, leg_length_mm, leg_direction,
                                    first_length_mm)

    sets, bars = [], []
    for run in _group_uniform_runs(rows_with_ivs, _intervals_equal):
        if len(run) < 2:
            _direction_single_row_bars(run, _make_line, _first_mm, _pieces, normal, bars)
            continue
        _direction_run_sets(run, row_index, _make_line, _first_mm, _pieces, normal, sets, bars)
    notes = _direction_short_notes(dropped_short, own_dia_mm, own_axis, min_bar_mm)
    return {'sets': sets, 'bars': bars, 'notes': notes}


# ══════════════════════════════════════════════════════════════════════════
# Perimeter Closure U-Bars — ONE continuous Set per polygon EDGE (Phase 3.5)
# ══════════════════════════════════════════════════════════════════════════

# PHASE 3.5.3/3.5.4 item 3 — test offset for the empirical
# inward-normal resolution below, mm. Raised from 1.0mm to 10.0mm
# (Phase 3.5.4): live U-Bar failures persisted with the smaller
# offset — a 1mm test point sits too close to a real, tessellated
# boundary (Revit-side coordinate/tolerance noise, or the ray-casting
# test itself landing ambiguously right at an edge), producing
# occasional false reads. 10mm clears that comfortably while staying
# well inside even a narrow structural rib (e.g. this module's own
# 200mm-wide-rib-between-two-holes test case leaves 90mm of margin on
# each side) and well below slab_topology's own 15mm minimum edge
# length, so it never crosses past the edge's own extent either.
_INWARD_NORMAL_TEST_OFFSET_MM = 10.0


def _resolve_inward_normal_mm(p0_mm, p1_mm, raw_normal, is_hole, topo, outer, large_holes):
    """
    PHASE 3.5.3 item 2 FIX — which of the two directions perpendicular
    to this edge actually points into REAL material, decided by
    testing directly against slab_topology.point_in_material_mm (the
    same ground-truth material test this module already trusts
    elsewhere for leg-tip validation) — not by trusting the
    theoretical "outer boundary CCW / hole CW" Revit winding
    convention this function used to assume unconditionally. That
    convention is common but not GUARANTEED for every real,
    tessellated boundary (edited sketches, self-intersection repairs,
    imported geometry) — live U-Bar failures traced to exactly that:
    an inward_normal computed from winding alone, pointing outward for
    some real edges. The geometry itself is now the source of truth,
    not an assumption about how Revit built the loop.

    Tests a point offset _INWARD_NORMAL_TEST_OFFSET_MM from the edge's
    own midpoint along `raw_normal`; if that lands in material,
    raw_normal IS the inward normal. Otherwise tests the FLIPPED
    direction. If NEITHER test point lands in material (a
    pathologically thin sliver this test can't resolve either way),
    falls back to the theoretical winding-based convention (raw_normal
    for the outer boundary, flipped for a hole loop) as a last resort
    rather than guessing further.

    Args:
        p0_mm, p1_mm     ((float,float)): this edge's own endpoints, mm.
        raw_normal       ((float,float)): the winding-derived normal
                         from slab_topology.polygon_edges_mm, unit.
        is_hole          (bool): whether this edge belongs to a hole
                         loop — only consulted for the last-resort
                         fallback.
        topo, outer, large_holes  as elsewhere — passed straight to
                         point_in_material_mm.

    Returns:
        (nx, ny) — unit vector, empirically confirmed (or, in the
        fallback case, assumed) to point into material.
    """
    mx = (p0_mm[0] + p1_mm[0]) / 2.0
    my = (p0_mm[1] + p1_mm[1]) / 2.0

    def _in_material(direction):
        return topo.point_in_material_mm(
            mx + direction[0] * _INWARD_NORMAL_TEST_OFFSET_MM,
            my + direction[1] * _INWARD_NORMAL_TEST_OFFSET_MM,
            outer, large_holes)

    if _in_material(raw_normal):
        return raw_normal
    flipped = (-raw_normal[0], -raw_normal[1])
    if _in_material(flipped):
        return flipped
    return flipped if is_hole else raw_normal


def _snap_normal_to_cardinal_mm(p0_mm, p1_mm, normal, topo, outer, large_holes,
                                 test_offset_mm=_INWARD_NORMAL_TEST_OFFSET_MM):
    """
    PHASE 3.5.7 item 3 — snap `normal` (already confirmed to point into
    material, via _resolve_inward_normal_mm) to whichever CARDINAL
    direction (+X, -X, +Y, -Y) it is closest to, so a U-bar leg on a
    DIAGONAL/chamfered edge still runs parallel to the main
    reinforcement mat's own X/Y bar directions — a leg embedded in the
    mat should read, and lap, as part of it rather than crossing it at
    an arbitrary diagonal angle.

    Never sacrifices correctness for this constructability preference:
    re-verifies the SNAPPED direction still points into material
    before accepting it (via the same point_in_material_mm ground
    truth this module already trusts elsewhere) — for a chamfer close
    to another hole/the outer boundary, snapping to a cardinal
    direction could point the leg where the diagonal one didn't. Falls
    back to the original, already-confirmed `normal` unchanged if the
    snapped direction fails that check. For an edge whose `normal` is
    ALREADY cardinal (the ordinary axis-aligned case), the snap
    trivially returns the identical direction — no special-casing
    needed, since it's already the closest cardinal to itself.

    Returns:
        (nx, ny) — the snapped cardinal direction if confirmed safe,
        otherwise the original `normal` unchanged.
    """
    candidates = [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)]
    snapped = max(candidates, key=lambda c: c[0] * normal[0] + c[1] * normal[1])
    mx = (p0_mm[0] + p1_mm[0]) / 2.0
    my = (p0_mm[1] + p1_mm[1]) / 2.0
    if topo.point_in_material_mm(mx + snapped[0] * test_offset_mm,
                                  my + snapped[1] * test_offset_mm,
                                  outer, large_holes):
        return snapped
    return normal


def _link_loop_edge(DB, p0_mm, p1_mm, bottom_z_ft, top_z_ft):
    """
    A closed 4-segment vertical rectangle spanning the SHORT edge
    p0_mm->p1_mm (a StirrupTie-style tie), used by _build_edge_ubars
    whenever an edge is too short for even one corner-inset U-bar —
    the same narrow-zone closed-link fallback footing_rebar/older
    floor_rebar phases already established, just anchored to the
    edge's own two endpoints instead of a scanline interval's.
    """
    x0, y0 = _round_mm(p0_mm[0]), _round_mm(p0_mm[1])
    x1, y1 = _round_mm(p1_mm[0]), _round_mm(p1_mm[1])
    c0 = DB.XYZ(x0 / _MM_PER_FT, y0 / _MM_PER_FT, bottom_z_ft)
    c1 = DB.XYZ(x1 / _MM_PER_FT, y1 / _MM_PER_FT, bottom_z_ft)
    c2 = DB.XYZ(x1 / _MM_PER_FT, y1 / _MM_PER_FT, top_z_ft)
    c3 = DB.XYZ(x0 / _MM_PER_FT, y0 / _MM_PER_FT, top_z_ft)
    corners = [c0, c1, c2, c3]
    return [DB.Line.CreateBound(corners[i], corners[(i + 1) % 4]) for i in range(4)]

_LEG_SAMPLE_STEP_MM = 50.0
_SET_SPACING_SLACK_MM = 0.01
# |edge . leg| above this: the leg was snapped to X/Y on an oblique edge (_snap_normal_to_cardinal_mm)
_SKEW_TOLERANCE = 1e-9


def mat_rows_mm(xmin_mm, xmax_mm, ymin_mm, ymax_mm, dia_x_mm, dia_y_mm, spacing_mm, footing_mod):
    """
    Row coordinates of a main mat, exactly as _build_direction_bars lays them:
    along_x rows are Y values, along_y rows are X values.
    """
    return {'x': exact_spaced_mm(ymin_mm + dia_y_mm / 2.0, ymax_mm - dia_y_mm / 2.0, spacing_mm),
            'y': exact_spaced_mm(xmin_mm + dia_x_mm / 2.0, xmax_mm - dia_x_mm / 2.0, spacing_mm)}


def _leg_in_material(topo, pos, inward_normal, leg_mm, outer, large_holes):
    """True if the whole leg (sampled every 50 mm, tip included) stays in material."""
    d = min(25.0, leg_mm)
    while True:
        if not topo.point_in_material_mm(pos[0] + inward_normal[0] * d,
                                         pos[1] + inward_normal[1] * d, outer, large_holes):
            return False
        if d >= leg_mm:
            return True
        d = min(d + _LEG_SAMPLE_STEP_MM, leg_mm)


def _edge_positions_at_mat_rows(p0, unit_dir, length_mm, rows, coord, contact_mm):
    """
    Distances along one edge where a closure U-bar sits beside each mat bar
    that ends on this edge: every U touches its bar on the same side
    (+coord), so the edge is ONE uniform Rebar Set; the U of the last bar,
    which would enter the side cover, is left out (the perpendicular edge's
    U-bars already close that corner). User decisions 2026-09-30 (T2.17).
    Returns [(dist_mm, side)] sorted by distance, side always +1.
    """
    if abs(unit_dir[coord]) < 1e-6:
        return []
    out = []
    for r in rows:
        if not 0.0 <= (r - p0[coord]) / unit_dir[coord] <= length_mm:
            continue
        dist = (r + contact_mm - p0[coord]) / unit_dir[coord]
        if 0.0 <= dist <= length_mm:
            out.append((dist, 1.0))
    return sorted(out)


def _uniform_runs(dists, tol_mm=0.5):
    """Split sorted distances into maximal runs of equal step."""
    runs = []
    for d in dists:
        if len(runs) and len(runs[-1]) >= 2 and \
                abs((d - runs[-1][-1]) - (runs[-1][1] - runs[-1][0])) <= tol_mm:
            runs[-1].append(d)
        elif len(runs) and len(runs[-1]) == 1:
            runs[-1].append(d)
        else:
            runs.append([d])
    return runs


def _closure_loop_edges(topo, is_hole, loop, raw_loop):
    """A loop's edges, falling back to a self-intersected hole's own raw boundary."""
    edges = topo.polygon_edges_mm(loop)
    # PHASE 3.5.6 item 3 — offset_polygon_mm's own disclosed
    # limitation (slab_topology.py module docstring): a narrow
    # re-entrant notch offset outward by more than ~2x the cover
    # (always the case for a hole, which is grown OUTWARD, away
    # from material) can self-intersect into a bow-tied polygon
    # that isn't detected or repaired. That failure mode doesn't
    # raise an exception — it just quietly produces very few (or
    # zero) valid edges once _MIN_EDGE_LENGTH_MM filters them, so
    # a real "large" opening (by area) can end up with NO
    # perimeter closure U-bars at all with no error anywhere.
    # Flagged here as the earliest point this is detectable.
    #
    # BUG FIX (2026-09-01) — reported live as "en los huecos de los
    # forjados no coloca Ubars como debería": rather than leaving
    # this hole with whatever handful of degenerate edges survived
    # (often zero), retry with the hole's OWN raw, un-offset
    # boundary — real Revit tessellation, so it cannot self-
    # intersect the way an outward-grown offset can. The closure
    # bar's back then sits exactly on the hole's true edge for this
    # one opening (no cover margin from THIS bar to the void) —
    # disclosed via the warning below — instead of getting no
    # closure U-bars at all.
    if is_hole and len(edges) < 3:
        cx = sum(p[0] for p in loop) / len(loop)
        cy = sum(p[1] for p in loop) / len(loop)
        offset_edge_count = len(edges)
        retried = False
        if raw_loop is not None:
            raw_edges = topo.polygon_edges_mm(raw_loop)
            if len(raw_edges) >= 3:
                edges = raw_edges
                retried = True
        _log_info(u'rebarautomate', u'WARNING [floor_rebar]: a large interior opening near '
              u'({:.0f}, {:.0f}) mm produced only {} valid edge(s) after the '
              u'cover offset — it likely self-intersected (a narrow notch '
              u'offset outward by more than ~2x the cover). {}'.format(
                  cx, cy, offset_edge_count,
                  u'Falling back to this opening\'s own raw (un-offset) '
                  u'boundary for its closure U-bars — no cover margin on '
                  u'this one edge run, verify manually.' if retried else
                  u'No raw fallback boundary was available either — this '
                  u'opening will get FEW OR NO perimeter closure U-bars. '
                  u'Verify this opening manually, or widen the narrow notch.'))
    return edges


def _facing(v, ref):
    """Plan vector v as (x, y, 0.0), flipped if it points away from ref."""
    if v[0] * ref[0] + v[1] * ref[1] < 0.0:
        return -v[0], -v[1], 0.0
    return v[0], v[1], 0.0


class _ClosureEdge(object):
    """One loop edge's closure U-bar context, shared by the per-edge helpers below."""

    def __init__(self, p0, p1, unit_dir, length_mm, inward_normal, is_hole,
                 nominal_leg_mm, spacing_mm, bz, tz, topo, footing_mod, DB, outer, large_holes):
        self.p0, self.p1, self.unit_dir, self.length_mm = p0, p1, unit_dir, length_mm
        self.inward_normal, self.is_hole = inward_normal, is_hole
        self.nominal_leg_mm, self.spacing_mm, self.bz, self.tz = nominal_leg_mm, spacing_mm, bz, tz
        self.topo, self.footing_mod, self.DB = topo, footing_mod, DB
        self.outer, self.large_holes = outer, large_holes
        self.normal_vec = DB.XYZ(unit_dir[0], unit_dir[1], 0.0)
        self.leg_dir = DB.XYZ(inward_normal[0], inward_normal[1], 0.0)
        # T11b (2026-12-07): on an oblique edge the leg snapped to X/Y is not square to the edge, so the edge
        # direction is not the normal of the U-bar's plane and Revit returned None (68 U-bars on curved and
        # oblique slabs). Each bar then takes the horizontal perpendicular to its leg and a closed link the one
        # to the edge; a set keeps the edge direction, so ui.py still sends it to a varying set.
        self.bar_normal, self.link_normal = self.normal_vec, self.leg_dir
        if abs(unit_dir[0] * inward_normal[0] + unit_dir[1] * inward_normal[1]) > _SKEW_TOLERANCE:
            self.bar_normal = DB.XYZ(*_facing((-inward_normal[1], inward_normal[0]), unit_dir))
            self.link_normal = DB.XYZ(*_facing((-unit_dir[1], unit_dir[0]), inward_normal))

    def chain_at(self, pos):
        x_mm, y_mm = _round_mm(pos[0]), _round_mm(pos[1])
        p_bottom = self.DB.XYZ(x_mm / _MM_PER_FT, y_mm / _MM_PER_FT, self.bz)
        p_top = self.DB.XYZ(x_mm / _MM_PER_FT, y_mm / _MM_PER_FT, self.tz)
        back = self.DB.Line.CreateBound(p_bottom, p_top)
        return self.footing_mod.add_end_hooks(back, self.nominal_leg_mm, self.leg_dir,
                                              at_start=True, at_end=True)

    # BUG FIX (2026-09-02, round 3) — reported live: even after the
    # round-2 fix, a hole edge that DOES clear the standard
    # corner-inset span (usable_hi > usable_lo, so it never enters
    # the "too short" branch below at all) can still end up with
    # only ONE U-bar, because `footing_mod._evenly_spaced` itself
    # returns a single midpoint whenever the *usable* span between
    # the two full-corner-inset margins is <= spacing_mm — round 2
    # only retried the relaxed margin inside the "too short"
    # branch, never for this case. Factored out as one helper so
    # BOTH call sites (the "too short" branch below, and the
    # normal branch's own single-position case further down) can
    # retry the SAME relaxed margin (nominal_leg_mm / 2, still
    # clear of the shared corner) at the SAME spacing_mm the main
    # perimeter runs at, per explicit user request ("igual que la
    # distancia entre barras... del contorno del forjado").
    def relaxed_spaced_positions(self, margin_mm):
        """Returns (dists_mm, positions) — both [] if the margin
        doesn't leave a usable span, or if any resulting leg tip
        would land outside real material."""
        p0, unit_dir, inward_normal = self.p0, self.unit_dir, self.inward_normal
        nominal_leg_mm, topo = self.nominal_leg_mm, self.topo
        lo, hi = margin_mm, self.length_mm - margin_mm
        if hi <= lo:
            return [], []
        dists = self.footing_mod._evenly_spaced(lo, hi, self.spacing_mm)
        candidates = [(p0[0] + unit_dir[0] * d, p0[1] + unit_dir[1] * d)
                      for d in dists]
        if all(topo.point_in_material_mm(
                pos[0] + inward_normal[0] * nominal_leg_mm,
                pos[1] + inward_normal[1] * nominal_leg_mm,
                self.outer, self.large_holes) for pos in candidates):
            return dists, candidates
        return [], []

    # BUG FIX (2026-09-02, round 5) — explicit user request: for a
    # small hole (500x500mm, 580mm edges after cover growth, 400mm
    # anchorage leg), the relaxed margin above (leg/2 = 200mm)
    # only leaves 180mm of usable span — never enough for a
    # second bar at the main perimeter's own spacing_mm, so every
    # such edge kept getting exactly 1 bar. The user's own
    # structural judgement: this specific hole should get AT
    # LEAST _HOLE_MIN_BARS U-bars per edge — worth a genuinely
    # TIGHTER corner margin than the perimeter's own convention,
    # for hole edges only. Only used for is_hole edges, and only
    # once the SAME-spacing relaxed attempt above has already
    # failed to produce _HOLE_MIN_BARS bars — every leg tip is
    # still individually checked against real material via
    # point_in_material_mm, so this never places a bar that
    # would poke through a rib or the outer boundary.
    def hole_min_bar_positions(self, min_bars, margin_mm):
        """Returns (dists_mm, positions) evenly distributing
        exactly `min_bars` positions between margin_mm and
        length_mm - margin_mm — [] if that margin leaves no
        usable span, or if any leg tip would land outside real
        material."""
        p0, unit_dir, inward_normal = self.p0, self.unit_dir, self.inward_normal
        nominal_leg_mm, topo = self.nominal_leg_mm, self.topo
        lo, hi = margin_mm, self.length_mm - margin_mm
        if hi <= lo:
            return [], []
        if min_bars <= 1:
            dists = [(lo + hi) / 2.0]
        else:
            step = (hi - lo) / float(min_bars - 1)
            dists = [lo + i * step for i in range(min_bars)]
        candidates = [(p0[0] + unit_dir[0] * d, p0[1] + unit_dir[1] * d)
                      for d in dists]
        if all(topo.point_in_material_mm(
                pos[0] + inward_normal[0] * nominal_leg_mm,
                pos[1] + inward_normal[1] * nominal_leg_mm,
                self.outer, self.large_holes) for pos in candidates):
            return dists, candidates
        return [], []

    def try_hole_min_bars(self):
        """Only for is_hole edges: a tighter corner margin
        (nominal_leg_mm / 4) aimed at fitting _HOLE_MIN_BARS
        evenly-spaced bars. Returns (dists_mm, positions), both
        [] if not applicable/not achievable."""
        if not self.is_hole:
            return [], []
        return self.hole_min_bar_positions(_HOLE_MIN_BARS, self.nominal_leg_mm / 4.0)

    def make_set(self, dists, candidates):
        array_length_mm = abs(dists[-1] - dists[0])
        materialized = [{'curves': self.chain_at(pos), 'normal': self.bar_normal}
                        for pos in candidates]
        return {
            'curves': materialized[0]['curves'], 'normal': self.normal_vec,
            'array_length_mm': array_length_mm, 'spacing_mm': self.spacing_mm,
            'materialized_bars': materialized, 'style': None,
            'is_hole': self.is_hole,
        }


def _use_mat_rows(edge, mat_rows, is_x_anchor):
    """True if this edge's U-bars follow the mat rows (T2.17) rather than the spaced cascade."""
    use_mat_rows = mat_rows is not None
    if use_mat_rows and edge.is_hole:
        # A hole edge keeps the user's minimum of _HOLE_MIN_BARS U-bars
        # (2026-09-02): if too few mat bars end on it, the hole cascade
        # below places them instead.
        axis_key = 'x' if is_x_anchor else 'y'
        hole_slots = _edge_positions_at_mat_rows(
            edge.p0, edge.unit_dir, edge.length_mm, mat_rows[axis_key], 1 if is_x_anchor else 0,
            (mat_rows[axis_key + '_dia_mm'] + mat_rows[axis_key + '_ubar_dia_mm']) / 2.0)
        use_mat_rows = len(hole_slots) >= _HOLE_MIN_BARS
    return use_mat_rows


def _mat_row_edge_ubars(edge, mat_rows, is_x_anchor, target_sets, target_bars, debug_failed_edges):
    """One U-bar beside each mat bar ending on this edge, grouped into uniform Rebar Sets."""
    p0, p1, unit_dir, length_mm = edge.p0, edge.p1, edge.unit_dir, edge.length_mm
    inward_normal, nominal_leg_mm, is_hole = edge.inward_normal, edge.nominal_leg_mm, edge.is_hole
    bz, tz = edge.bz, edge.tz
    axis_key = 'x' if is_x_anchor else 'y'
    contact_mm = (mat_rows[axis_key + '_dia_mm'] + mat_rows[axis_key + '_ubar_dia_mm']) / 2.0
    # along_x rows are Y values (coord 1); along_y rows are X values (coord 0)
    slots = _edge_positions_at_mat_rows(
        p0, unit_dir, length_mm, mat_rows[axis_key], 1 if is_x_anchor else 0, contact_mm)
    if not slots:
        return
    kept = [(d, side) for d, side in slots
            if _leg_in_material(edge.topo, (p0[0] + unit_dir[0] * d, p0[1] + unit_dir[1] * d),
                                inward_normal, nominal_leg_mm, edge.outer, edge.large_holes)]
    dropped = len(slots) - len(kept)
    if dropped:
        _log_info(u'rebarautomate', u'INFO [floor_rebar]: edge at ({:.0f},{:.0f})mm — {} of {} closure U-bar(s) '
              u'dropped: their {:.0f}mm leg would leave the material.'.format(
                  p0[0], p0[1], dropped, len(slots), nominal_leg_mm))
    if not kept:
        target_bars.append({'curves': _link_loop_edge(edge.DB, p0, p1, bz, tz), 'normal': edge.link_normal,
                            'style': 'StirrupTie', 'is_hole': is_hole})
        return
    try:
        for side in (1.0, -1.0):
            for run in _uniform_runs([d for d, sd in kept if sd == side]):
                positions = [(p0[0] + unit_dir[0] * d, p0[1] + unit_dir[1] * d) for d in run]
                if len(run) == 1:
                    target_bars.append({'curves': edge.chain_at(positions[0]), 'normal': edge.bar_normal,
                                        'style': None, 'is_hole': is_hole})
                    continue
                ubar_set = edge.make_set(run, positions)
                # a hair over the true step, so Revit's maximum-spacing
                # layout never rounds up to one bar too many
                ubar_set['spacing_mm'] = (run[1] - run[0]) + _SET_SPACING_SLACK_MM
                target_sets.append(ubar_set)
    except _EDGE_EXCEPTION_TYPES as e:
        _log_info(u'rebarautomate', u'WARNING [floor_rebar]: closure U-bars on edge at ({:.0f},{:.0f})mm FAILED '
              u'({}) — skipping this edge only.'.format(p0[0], p0[1], e))
        debug_failed_edges.append({'p0_mm': p0, 'p1_mm': p1, 'bz_ft': bz, 'tz_ft': tz,
                                   'inward_normal': inward_normal, 'error': str(e)})


def _short_edge_ubars(edge, target_sets, target_bars, debug_failed_edges):
    """An edge too short for corner-inset spacing: relaxed, hole-minimum, centred, else a closed link."""
    p0, p1, unit_dir, length_mm = edge.p0, edge.p1, edge.unit_dir, edge.length_mm
    inward_normal, nominal_leg_mm, is_hole = edge.inward_normal, edge.nominal_leg_mm, edge.is_hole
    bz, tz, spacing_mm = edge.bz, edge.tz, edge.spacing_mm
    # BUG FIX (2026-09-02) — reported live against a real
    # small floor opening (580mm edges): this branch used
    # to go STRAIGHT to a closed link (a rectangle running
    # ALONG the edge, in the SAME vertical plane as the
    # opening's own face) whenever the edge was too short
    # to fit evenly-SPACED U-bars with corner insets —
    # even though the edge is often still long enough for
    # exactly ONE open U-bar centred on it, whose legs run
    # PERPENDICULAR into the surrounding material (the
    # anchorage a closure U-bar exists for in the first
    # place — "deberían ser Ubars en perpendicular a esa
    # cara, no links en paralelo"). Now tries a single
    # centred U-bar first, using the SAME material check
    # (leg_tips_ok, below) at just that one position —
    # only falling back to the closed link if even a
    # CENTRED leg would land outside real material (a
    # genuinely narrow rib, e.g. between two openings,
    # where no perpendicular leg fits at all).
    # BUG FIX (2026-09-02, round 2) — reported live: hole
    # edges long enough for more than one U-bar were still
    # only getting ONE, centred, because this whole branch
    # only fires when the edge is too short for the main
    # perimeter's own CORNER-INSET spacing (margin =
    # nominal_leg_mm at each end). Per explicit user
    # request ("igual que la distancia entre Ubars del
    # contorno del forjado"), try a RELAXED margin
    # (nominal_leg_mm / 2 — still clear of the shared
    # corner, just not the full corner-inset the main
    # perimeter uses) and the SAME spacing_mm the main
    # perimeter runs at; if that fits >= 1 position with
    # every leg tip landing in real material, use it
    # (multiple bars become a Set, same as the main
    # perimeter's own multi-position path) — only falling
    # back to the single full-corner-inset centred bar (and
    # ultimately the closed link) if even the relaxed
    # margin doesn't fit.
    relaxed_dists, relaxed_positions = edge.relaxed_spaced_positions(
        nominal_leg_mm / 2.0)

    if len(relaxed_positions) >= 2:
        target_sets.append(edge.make_set(relaxed_dists, relaxed_positions))
        _log_info(u'rebarautomate', u'INFO [floor_rebar]: edge at ({:.0f},{:.0f})mm, length '
              u'{:.0f}mm, too short for the main perimeter\'s own '
              u'corner-inset spacing but fit {} open U-bars at the '
              u'same {:.0f}mm spacing, relaxed corner margin.'.format(
                  p0[0], p0[1], length_mm, len(relaxed_positions), spacing_mm))
        return

    hole_dists, hole_positions = edge.try_hole_min_bars()
    if len(hole_positions) >= 2:
        target_sets.append(edge.make_set(hole_dists, hole_positions))
        _log_info(u'rebarautomate', u'INFO [floor_rebar]: edge at ({:.0f},{:.0f})mm, length '
              u'{:.0f}mm, too short for {} open U-bars even at a '
              u'relaxed margin — fit {} at a TIGHTER hole-only '
              u'corner margin instead (leg {:.0f}mm).'.format(
                  p0[0], p0[1], length_mm, _HOLE_MIN_BARS,
                  len(hole_positions), nominal_leg_mm))
        return
    if len(relaxed_positions) == 1:
        target_bars.append({'curves': edge.chain_at(relaxed_positions[0]),
                             'normal': edge.bar_normal, 'style': None,
                             'is_hole': is_hole})
        _log_info(u'rebarautomate', u'INFO [floor_rebar]: edge at ({:.0f},{:.0f})mm, length '
              u'{:.0f}mm, too short for spaced U-bars (leg {:.0f}mm) '
              u'— placed ONE open U-bar centred on the edge '
              u'instead.'.format(p0[0], p0[1], length_mm, nominal_leg_mm))
        return

    mid_pos = (p0[0] + unit_dir[0] * (length_mm / 2.0),
               p0[1] + unit_dir[1] * (length_mm / 2.0))
    centred_leg_ok = edge.topo.point_in_material_mm(
        mid_pos[0] + inward_normal[0] * nominal_leg_mm,
        mid_pos[1] + inward_normal[1] * nominal_leg_mm,
        edge.outer, edge.large_holes)
    if centred_leg_ok:
        target_bars.append({'curves': edge.chain_at(mid_pos),
                             'normal': edge.bar_normal, 'style': None,
                             'is_hole': is_hole})
        _log_info(u'rebarautomate', u'INFO [floor_rebar]: edge at ({:.0f},{:.0f})mm, length '
              u'{:.0f}mm, too short for spaced U-bars (leg {:.0f}mm) '
              u'— placed ONE open U-bar centred on the edge '
              u'instead.'.format(p0[0], p0[1], length_mm, nominal_leg_mm))
        return

    chain = _link_loop_edge(edge.DB, p0, p1, bz, tz)
    # BUG FIX (2026-09-02) — reported live as "Rebar.
    # CreateFromCurves returned None" for every outer
    # edge, footing AND floor alike; confirmed with a
    # live NullReferenceException against a real
    # footing (id 1317591) using the exact geometry
    # this branch builds. _link_loop_edge's own closed
    # rectangle lies in the plane spanned by the EDGE
    # direction (unit_dir) and Z — the open U-bar
    # shape's `normal_vec` (= unit_dir) was being reused
    # here unchanged, but THIS shape's own plane normal
    # must be perpendicular to unit_dir instead, i.e.
    # the inward/leg direction — the exact same class
    # of "curves' own plane vs a normal that's actually
    # IN that plane" bug already fixed once this session
    # for the wall Top U-bar. Confirmed live: the same
    # rectangle with `leg_dir` as normal creates fine
    # (Shape 31); with `normal_vec` it throws a real
    # NullReferenceException, not just "returned None".
    target_bars.append({'curves': chain, 'normal': edge.link_normal, 'style': 'StirrupTie',
                         'is_hole': is_hole})
    # DIAGNOSTIC (2026-09-02) — surfaces WHY an edge fell
    # back to a single closed link instead of open,
    # evenly-spaced U-bars, so a next run can tell
    # "genuinely short edge" apart from "nominal_leg_mm
    # computed too large" without guessing. Printed
    # AND recorded — debug_failed_edges is already
    # returned to the caller and its count surfaced in
    # ui.py's error list.
    _log_info(u'rebarautomate', u'INFO [floor_rebar]: edge at ({:.0f},{:.0f})mm, length '
          u'{:.0f}mm, fell back to ONE closed link — even a CENTRED '
          u'leg ({:.0f}mm) would land outside material (genuinely '
          u'narrow rib).'.format(
              p0[0], p0[1], length_mm, nominal_leg_mm))
    debug_failed_edges.append({
        'p0_mm': p0, 'p1_mm': p1, 'bz_ft': bz, 'tz_ft': tz,
        'inward_normal': inward_normal,
        'error': u'even a centred leg ({:.0f}mm, {:.0f}mm edge) would '
                 u'land outside material — closed link used instead of '
                 u'open U-bars'.format(nominal_leg_mm, length_mm),
    })


def _spaced_edge_ubars(edge, usable_lo, usable_hi, target_sets, target_bars, debug_failed_edges):
    """Corner-inset, evenly spaced U-bars along an edge, else a closed link if a leg leaves the material."""
    p0, p1, unit_dir, length_mm = edge.p0, edge.p1, edge.unit_dir, edge.length_mm
    inward_normal, nominal_leg_mm, is_hole = edge.inward_normal, edge.nominal_leg_mm, edge.is_hole
    bz, tz = edge.bz, edge.tz
    dists_mm = edge.footing_mod._evenly_spaced(usable_lo, usable_hi, edge.spacing_mm)
    positions = [(p0[0] + unit_dir[0] * d, p0[1] + unit_dir[1] * d) for d in dists_mm]

    leg_tips_ok = all(
        edge.topo.point_in_material_mm(
            pos[0] + inward_normal[0] * nominal_leg_mm,
            pos[1] + inward_normal[1] * nominal_leg_mm,
            edge.outer, edge.large_holes)
        for pos in positions)
    if not leg_tips_ok:
        chain = _link_loop_edge(edge.DB, p0, p1, bz, tz)
        # Same normal fix as the "too short" branch above.
        target_bars.append({'curves': chain, 'normal': edge.link_normal, 'style': 'StirrupTie',
                             'is_hole': is_hole})
        # Same diagnostic purpose as above — this branch
        # means the edge itself is long enough, but at least
        # one U-bar leg tip would land outside real material.
        _log_info(u'rebarautomate', u'INFO [floor_rebar]: edge at ({:.0f},{:.0f})mm, length '
              u'{:.0f}mm, fell back to ONE closed link — at least one '
              u'U-bar leg tip ({:.0f}mm) would land outside material.'.format(
                  p0[0], p0[1], length_mm, nominal_leg_mm))
        debug_failed_edges.append({
            'p0_mm': p0, 'p1_mm': p1, 'bz_ft': bz, 'tz_ft': tz,
            'inward_normal': inward_normal,
            'error': u'U-bar leg tip ({:.0f}mm) would land outside material '
                     u'— closed link used instead of open U-bars'.format(
                         nominal_leg_mm),
        })
        return

    if len(positions) == 1:
        # BUG FIX (2026-09-02, round 3) — see
        # _relaxed_spaced_positions's own comment above: this
        # edge clears the standard corner-inset span but
        # `_evenly_spaced` still only fit ONE position within
        # it (usable span <= spacing_mm) — retry with the
        # relaxed margin before settling for a single bar, so
        # a hole edge long enough for 2+ U-bars at the main
        # perimeter's own spacing actually gets them.
        relaxed_dists, relaxed_positions = edge.relaxed_spaced_positions(
            nominal_leg_mm / 2.0)
        if len(relaxed_positions) >= 2:
            target_sets.append(edge.make_set(relaxed_dists, relaxed_positions))
        else:
            # Same hole-only, tighter-margin, minimum-bar-count
            # fallback as the "too short" branch above.
            hole_dists, hole_positions = edge.try_hole_min_bars()
            if len(hole_positions) >= 2:
                target_sets.append(edge.make_set(hole_dists, hole_positions))
            else:
                target_bars.append({'curves': edge.chain_at(positions[0]),
                                     'normal': edge.bar_normal, 'style': None,
                                     'is_hole': is_hole})
    else:
        target_sets.append(edge.make_set(dists_mm, positions))


def _build_edge_ubars(topo, footing_mod, DB, outer, large_holes,
                       x_leg_mm, x_spacing_mm, b1_z_ft, t1_z_ft,
                       y_leg_mm, y_spacing_mm, b2_z_ft, t2_z_ft,
                       raw_holes=None, mat_rows=None):
    """
    PHASE 3.5 item 5 — STRUCTURAL REWRITE: perimeter closure U-bars are
    no longer derived from the main grid's scanline (which fragmented a
    single continuous boundary into one bar per row interval, breaking
    at every hole/chamfer transition). Instead, this walks the floor's
    own TOPOLOGICAL polygon — the outer boundary plus every large
    interior opening, each already cover-offset by the caller — one
    EDGE (vertex-to-vertex straight segment) at a time, and produces
    ONE continuous Rebar Set of U-bars spanning that edge's ENTIRE
    length, corner-to-corner. A real slab edge closes with one
    uninterrupted run of ties, not a chain of fragments — this matches
    that reality directly instead of reconstructing it from a
    perpendicular scan.

    Per edge:
      - Classified as X-anchoring (edge runs mostly along Y — it is
        where the along_x mat's bars TERMINATE, so it needs to anchor
        B1/T1) or Y-anchoring (edge runs mostly along X — anchors
        B2/T2), by comparing the edge's own unit direction components;
        a perfectly diagonal edge (|ux| == |uy|) ties to Y, an
        arbitrary but harmless tie-break.
      - U-bar positions are distributed EVENLY along the edge's own
        length, INSET FROM EACH VERTEX by that anchor's own nominal
        leg length (x_leg_mm/y_leg_mm) — "restando los recubrimientos
        en los vértices" — so two edges meeting at a corner never place
        a U-bar back exactly on the miter point, and their (differently
        directed) legs never crowd that shared corner.
      - Each U-bar's leg points along the edge's own WINDING-AWARE
        INWARD NORMAL (slab_topology.polygon_edges_mm) rather than a
        fixed +-X/+-Y — correct for a diagonal/chamfered edge, not just
        an axis-aligned one.
      - If the edge is too short to fit even ONE corner-inset U-bar
        (length <= 2x the nominal leg), it gets ONE closed link
        (_link_loop_edge) spanning its own full length instead — the
        same "too narrow for opposing legs -> closed tie" principle
        used everywhere else in this project, just per-edge now.
      - >= 2 positions along one edge become ONE Rebar Set
        (SetLayoutAsMaximumSpacing, propagated along the edge's own
        direction); a single position stays an individual bar.

    DISCLOSED LIMITATION: this version does NOT detect a U-bar leg from
    one edge crossing INTO a nearby, geometrically close edge/hole (a
    narrow rib between two openings, or between a hole and the outer
    boundary) UNLESS the resulting leg would actually cross into
    another opening or past the outer edge — checked directly via
    slab_topology.point_in_material_mm at every position's own leg
    tip, edge-by-edge: if ANY position along an edge would poke a leg
    into material that isn't there (e.g. a narrow rib between two
    holes, or a hole close to the outer boundary), the WHOLE edge
    falls back to ONE closed link spanning its own full length instead
    of open U-bars — same "too narrow for opposing legs -> closed tie"
    principle as the too-short-edge case above, just triggered by an
    actual collision instead of by raw edge length. This is a courser
    check than the old scanline's own per-row interval width (it
    doesn't shrink/adjust anything mid-edge, only flips the WHOLE edge
    to a link), but it directly restores "narrow rib gets a closed
    link, not colliding legs" without reintroducing a shrunk/degenerate
    leg length.

    Args:
        topo, footing_mod, DB   as elsewhere.
        outer, large_holes      (already cover-offset) polygons, mm —
                                see build_floor_reinforcement.
        x_leg_mm, x_spacing_mm  (float): nominal leg length / row
                                spacing for X-anchoring edges (B1/T1).
        b1_z_ft, t1_z_ft        (float): Z, ft, for X-anchoring edges'
                                back spine (bottom mat to top mat).
        y_leg_mm, y_spacing_mm  (float): same, for Y-anchoring edges
                                (B2/T2).
        b2_z_ft, t2_z_ft        (float): Z, ft, for Y-anchoring edges.
        raw_holes               (list[list[(float,float)]] or None):
                                BUG FIX (2026-09-01) — the SAME holes as
                                `large_holes`, BEFORE the cover offset,
                                same order/count. Reported live: "en los
                                huecos de los forjados no coloca Ubars
                                como debería" — root cause is this
                                module's own disclosed self-intersection
                                limit (see module docstring's POLYGON
                                OFFSET note): growing a hole OUTWARD by
                                cover can fold a narrow/irregular opening
                                into a bow-tied polygon, which
                                polygon_edges_mm's own length filter then
                                reduces to < 3 valid edges — silently
                                ZERO closure U-bars for that hole, with
                                only a console warning, never a UI error.
                                When that happens for one hole, this
                                function now falls back to that hole's
                                OWN raw (un-offset) boundary instead of
                                leaving it with no edges at all — the
                                closure bar's back then sits exactly ON
                                the hole's real edge (no cover margin for
                                THIS bar only) rather than not existing.
                                Pass None (the old behaviour) only from a
                                caller that genuinely has no raw loops on
                                hand.

        mat_rows                (dict or None): T2.17 (user decision
                                2026-09-30) — {'x': along_x row Y values,
                                'y': along_y row X values, 'x_dia_mm',
                                'y_dia_mm' (mat bars), 'x_ubar_dia_mm',
                                'y_ubar_dia_mm'}. When given, every edge
                                gets one U-bar beside each mat bar that
                                ends on it, over the mat's whole zone,
                                grouped into uniform Rebar Sets; a position
                                whose leg would leave the material is
                                dropped on its own. None keeps the older
                                corner-inset spacing.

    Returns:
        {'x_bars': {'sets':[...],'bars':[...]},
         'y_bars': {'sets':[...],'bars':[...]},
         'debug_failed_edges': [{'p0_mm','p1_mm','bz_ft','tz_ft',
                                  'inward_normal','error'}, ...]}
        — x_bars/y_bars keep the exact per-direction shape
        build_floor_reinforcement's callers (ui.py's
        _create_perimeter_closure_ubars) already expect; debug_failed_edges
        (Phase 3.5.3 item 3) is empty in the normal case — a diagnostic
        record only (also already printed to the console by this
        function's own per-edge except block below); PHASE 3.5.4 —
        ui.py does NOT draw ModelCurve elements from this any more
        (creating one without a SketchPlane guaranteed to exactly
        contain the curve threw a hard exception mid-Transaction,
        rolling back the whole floor) — console telemetry only.
    """
    x_sets, x_bars_out = [], []
    y_sets, y_bars_out = [], []
    debug_failed_edges = []

    for is_hole, loop, raw_loop in _edge_ubar_loops(outer, large_holes, raw_holes):
        edges = _closure_loop_edges(topo, is_hole, loop, raw_loop)
        for (p0, p1, unit_dir, raw_inward_normal, length_mm) in edges:
            inward_normal = _edge_ubar_inward_normal(
                p0, p1, raw_inward_normal, is_hole, topo, outer, large_holes)
            is_x_anchor = abs(unit_dir[1]) > abs(unit_dir[0])
            if is_x_anchor:
                nominal_leg_mm, spacing_mm, bz, tz = x_leg_mm, x_spacing_mm, b1_z_ft, t1_z_ft
                target_sets, target_bars = x_sets, x_bars_out
            else:
                nominal_leg_mm, spacing_mm, bz, tz = y_leg_mm, y_spacing_mm, b2_z_ft, t2_z_ft
                target_sets, target_bars = y_sets, y_bars_out

            edge = _ClosureEdge(p0, p1, unit_dir, length_mm, inward_normal, is_hole,
                                nominal_leg_mm, spacing_mm, bz, tz,
                                topo, footing_mod, DB, outer, large_holes)
            _edge_ubar_place(edge, mat_rows, is_x_anchor, target_sets, target_bars,
                             debug_failed_edges, p0, p1, inward_normal,
                             nominal_leg_mm, length_mm, bz, tz)

    return {'x_bars': {'sets': x_sets, 'bars': x_bars_out},
            'y_bars': {'sets': y_sets, 'bars': y_bars_out},
            'debug_failed_edges': debug_failed_edges}


def _edge_ubar_loops(outer, large_holes, raw_holes):
    """(is_hole, loop, raw_loop) for the outer boundary, then every large hole."""
    raw_holes_list = list(raw_holes) if raw_holes is not None else [None] * len(large_holes)
    return [(False, outer, None)] + [
        (True, h, raw_holes_list[i] if i < len(raw_holes_list) else None)
        for i, h in enumerate(large_holes)]


def _edge_ubar_inward_normal(p0, p1, raw_inward_normal, is_hole, topo, outer, large_holes):
    """Leg direction of one edge: resolved against the material, then snapped to X/Y."""
    # PHASE 3.5.3 FIX — no longer derived from winding/CW-CCW
    # convention at all (see _resolve_inward_normal_mm's own
    # docstring for why that assumption isn't safe on real,
    # tessellated boundaries). Resolved empirically instead,
    # against the actual material via point_in_material_mm.
    inward_normal = _resolve_inward_normal_mm(
        p0, p1, raw_inward_normal, is_hole, topo, outer, large_holes)
    # PHASE 3.5.7 item 3 — align the leg with the main mat's
    # own X/Y bar directions on a diagonal/chamfered edge,
    # never at the cost of pointing outside material (see
    # _snap_normal_to_cardinal_mm's own docstring).
    inward_normal = _snap_normal_to_cardinal_mm(
        p0, p1, inward_normal, topo, outer, large_holes)
    return inward_normal


def _edge_ubar_place(edge, mat_rows, is_x_anchor, target_sets, target_bars,
                     debug_failed_edges, p0, p1, inward_normal,
                     nominal_leg_mm, length_mm, bz, tz):
    """U-bars of one edge, beside the mat rows or spaced along it; a failing edge is skipped."""
    if _use_mat_rows(edge, mat_rows, is_x_anchor):
        _mat_row_edge_ubars(edge, mat_rows, is_x_anchor, target_sets, target_bars,
                            debug_failed_edges)
        return

    # PHASE 3.5.2 item 1 — this edge's own curve construction
    # (and the material-containment check just before it) is
    # the ONLY thing in this loop that can throw a live Revit
    # exception (DB.Line.CreateBound on a degenerate/coincident
    # point pair). Previously an uncaught exception here
    # propagated all the way out of build_floor_reinforcement,
    # losing the WHOLE floor's reinforcement (main grid
    # included) over ONE bad edge — the "Internal Error x54"
    # reports. Isolated per-edge now: log the exact edge
    # geometry to the pyRevit console (telemetry only, no UI
    # pop-up — a single stray micro-edge must not interrupt the
    # user) and move on to the next edge, keeping every other
    # edge's reinforcement intact.
    try:
        usable_lo, usable_hi = nominal_leg_mm, length_mm - nominal_leg_mm
        if usable_hi <= usable_lo:
            _short_edge_ubars(edge, target_sets, target_bars, debug_failed_edges)
        else:
            _spaced_edge_ubars(edge, usable_lo, usable_hi, target_sets, target_bars,
                               debug_failed_edges)
    except _EDGE_EXCEPTION_TYPES as e:
        # PHASE 3.5.4/3.5.5 item 2 — `except Exception` alone
        # already catches .NET exceptions too (IronPython
        # unifies the CLR exception hierarchy with Python's
        # own — a bare DB.Line.CreateBound failure, e.g.
        # Autodesk.Revit.Exceptions.ArgumentException on a
        # degenerate point pair, IS a Python-catchable
        # Exception); _EDGE_EXCEPTION_TYPES also names
        # System.Exception explicitly, per an explicit request
        # for zero ambiguity that a .NET-side failure is
        # caught, so this return is unconditional: no edge,
        # however it fails, can escape this block and abort
        # the rest of the floor. This code is pure geometry (no
        # doc/Transaction open here — see _build_edge_ubars' own
        # Returns docstring), so there is nothing here that
        # could itself corrupt a Transaction; that risk lived
        # entirely in ui.py's now-removed ModelCurve drawing.
        _edge_ubar_record_failure(e, p0, p1, bz, tz, inward_normal, debug_failed_edges)
        return


def _edge_ubar_record_failure(e, p0, p1, bz, tz, inward_normal, debug_failed_edges):
    """Log a failed closure edge to the console and keep its diagnostic record."""
    _log_info(u'rebarautomate', u'WARNING [floor_rebar]: perimeter closure U-bar edge FAILED '
          u'({}) — p0=({:.3f}, {:.3f}) p1=({:.3f}, {:.3f}) mm, '
          u'bz={:.6f} tz={:.6f} ft — skipping this edge only, the '
          u'rest of the floor\'s reinforcement continues.'.format(
              e, p0[0], p0[1], p1[0], p1[1], bz, tz))
    # Diagnostic record only (Phase 3.5.3) — console
    # telemetry above already carries everything needed;
    # ui.py no longer draws ModelCurve elements from this
    # (Phase 3.5.4 item 2 — see build_floor_reinforcement's
    # own docstring for why that was removed).
    debug_failed_edges.append({
        'p0_mm': p0, 'p1_mm': p1, 'bz_ft': bz, 'tz_ft': tz,
        'inward_normal': inward_normal, 'error': str(e),
    })


# ══════════════════════════════════════════════════════════════════════════
# Orchestration
# ══════════════════════════════════════════════════════════════════════════

# Diagonal bars at opening corners (IStructE SMDSC 4th ed. 6.x(vii), D3 / T4.6):
# one 45° bar per convex corner, an anchorage length either side of the
# corner's bisector, set clear of the cover zone round the opening.
_DIAGONAL_MAX_CORNER_COS = -0.5   # corners sharper than 120° only
_DIAGONAL_MIN_HALF_FRACTION = 0.5


def _reach_in_material(topo, start, direction, max_mm, outer, large_holes):
    """Distance from start along direction that stays in material, up to max_mm."""
    reach = 0.0
    d = min(_LEG_SAMPLE_STEP_MM, max_mm)
    while True:
        if not topo.point_in_material_mm(start[0] + direction[0] * d,
                                         start[1] + direction[1] * d, outer, large_holes):
            return reach
        reach = d
        if d >= max_mm:
            return reach
        d = min(d + _LEG_SAMPLE_STEP_MM, max_mm)


def opening_corner_diagonals_mm(topo, raw_holes, outer, large_holes, cover_mm, bar_dia_mm,
                                half_length_mm):
    """Plan segments ((x0, y0), (x1, y1)) of the corner diagonals, and how many corners had no room."""
    segments = []
    skipped = 0
    offset_mm = math.sqrt(2.0) * cover_mm + bar_dia_mm
    for hole in raw_holes:
        n = len(hole)
        for i in range(n):
            vx, vy = hole[i]
            ux, uy = hole[i - 1][0] - vx, hole[i - 1][1] - vy
            wx, wy = hole[(i + 1) % n][0] - vx, hole[(i + 1) % n][1] - vy
            lu, lw = math.hypot(ux, uy), math.hypot(wx, wy)
            if lu < 1e-6 or lw < 1e-6:
                continue
            ux, uy, wx, wy = ux / lu, uy / lu, wx / lw, wy / lw
            if ux * wx + uy * wy < _DIAGONAL_MAX_CORNER_COS:
                continue
            sx, sy = ux + wx, uy + wy
            ls = math.hypot(sx, sy)
            bx, by = -sx / ls, -sy / ls
            cx, cy = vx + bx * offset_mm, vy + by * offset_mm
            # A re-entrant corner of the opening points its bisector into the hole.
            if not topo.point_in_material_mm(cx, cy, outer, large_holes):
                continue
            px, py = -by, bx
            reach_a = _reach_in_material(topo, (cx, cy), (px, py), half_length_mm, outer, large_holes)
            reach_b = _reach_in_material(topo, (cx, cy), (-px, -py), half_length_mm,
                                         outer, large_holes)
            if min(reach_a, reach_b) < _DIAGONAL_MIN_HALF_FRACTION * half_length_mm:
                skipped += 1
                continue
            segments.append(((cx - px * reach_b, cy - py * reach_b),
                             (cx + px * reach_a, cy + py * reach_a)))
    return segments, skipped


_UNBOUNDED_FT = 1.0e6


def _z_band_filter(DB, z_ft, pad_ft=1.0):
    """Quick BoundingBoxIntersectsFilter for boxes reaching z_ft (+/- pad_ft), unbounded in plan."""
    return DB.BoundingBoxIntersectsFilter(DB.Outline(
        DB.XYZ(-_UNBOUNDED_FT, -_UNBOUNDED_FT, z_ft - pad_ft),
        DB.XYZ(_UNBOUNDED_FT, _UNBOUNDED_FT, z_ft + pad_ft)))


def _slab_supports_mm(doc, DB, bounds_mm, bottom_z_ft, tol_mm=50.0, widths=None):
    """
    Walls and beams under the slab along X or Y: (x positions of the supports running along Y,
    y positions of those running along X), mm, merged within 50 mm. widths: two dicts (the supports along
    Y, along X) filled with {position: support width mm}, the widest at a merged position.
    """
    from System.Collections.Generic import List
    xmin, xmax, ymin, ymax = bounds_mm
    tol_ft = tol_mm / _MM_PER_FT
    along_y, along_x = [], []
    # one collector for both categories, prefiltered to boxes spanning the support level (the results are sorted
    # and merged below, so the order the elements come in does not matter)
    cats = List[DB.BuiltInCategory]([DB.BuiltInCategory.OST_Walls, DB.BuiltInCategory.OST_StructuralFraming])
    supports = DB.FilteredElementCollector(doc).WherePasses(DB.ElementMulticategoryFilter(cats)) \
        .WhereElementIsNotElementType().WherePasses(_z_band_filter(DB, bottom_z_ft - tol_ft))
    for el in supports:
        try:
            box = el.get_BoundingBox(None)
            curve = el.Location.Curve
        except Exception:
            continue
        if box is None or not isinstance(curve, DB.Line):
            continue
        if not (box.Min.Z < bottom_z_ft - tol_ft and box.Max.Z >= bottom_z_ft - tol_ft):
            continue
        p0, p1 = curve.GetEndPoint(0), curve.GetEndPoint(1)
        x0, x1 = sorted((p0.X * _MM_PER_FT, p1.X * _MM_PER_FT))
        y0, y1 = sorted((p0.Y * _MM_PER_FT, p1.Y * _MM_PER_FT))
        if x1 < xmin - tol_mm or x0 > xmax + tol_mm or y1 < ymin - tol_mm or y0 > ymax + tol_mm:
            continue
        d = curve.Direction
        if abs(d.Y) > 0.99:
            along_y.append((x0 + x1) / 2.0)
            width = (box.Max.X - box.Min.X) * _MM_PER_FT
        elif abs(d.X) > 0.99:
            along_x.append((y0 + y1) / 2.0)
            width = (box.Max.Y - box.Min.Y) * _MM_PER_FT
        else:
            continue
        if widths is not None:
            w, at = (widths[0], along_y[-1]) if abs(d.Y) > 0.99 else (widths[1], along_x[-1])
            w[at] = max(w.get(at, 0.0), width)

    def _merge(values, w):
        out = []
        for v in sorted(values):
            if not out or v - out[-1] > tol_mm:
                out.append(v)
            elif w is not None:
                w[out[-1]] = max(w.get(out[-1], 0.0), w.get(v, 0.0))
        return out
    return _merge(along_y, widths[0] if widths else None), _merge(along_x, widths[1] if widths else None)


def _merge_lines(values, tol_mm=300.0):
    out = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= tol_mm:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / float(len(g)) for g in out]


def _slab_columns_mm(doc, DB, bounds_mm, bottom_z_ft, tol_mm=50.0):
    """Columns standing under the slab: [(x, y, width_x, width_y)] mm."""
    xmin, xmax, ymin, ymax = bounds_mm
    tol_ft = tol_mm / _MM_PER_FT
    out = []
    for col in DB.FilteredElementCollector(doc).OfCategory(
            DB.BuiltInCategory.OST_StructuralColumns).WhereElementIsNotElementType() \
            .WherePasses(_z_band_filter(DB, bottom_z_ft - tol_ft)):
        box = col.get_BoundingBox(None)
        if box is None or not (box.Min.Z < bottom_z_ft - tol_ft and box.Max.Z >= bottom_z_ft - tol_ft):
            continue
        cx = (box.Min.X + box.Max.X) / 2.0 * _MM_PER_FT
        cy = (box.Min.Y + box.Max.Y) / 2.0 * _MM_PER_FT
        if xmin - tol_mm <= cx <= xmax + tol_mm and ymin - tol_mm <= cy <= ymax + tol_mm:
            out.append((cx, cy, (box.Max.X - box.Min.X) * _MM_PER_FT, (box.Max.Y - box.Min.Y) * _MM_PER_FT))
    return out


def _set_rows(DB, st):
    """(curve, unit normal, count, pitch mm) of a plain straight Set, else None."""
    curves = st.get('curves') or []
    spacing, length = st.get('spacing_mm') or 0.0, st.get('array_length_mm') or 0.0
    if len(curves) != 1 or not isinstance(curves[0], DB.Line) or spacing <= 0.0:
        return None
    count = int(math.ceil(length / spacing - 1e-6)) + 1 if length > 0 else 1
    pitch = length / (count - 1) if count > 1 else spacing
    return curves[0], st['normal'].Normalize(), count, pitch


def _restrip(DB, grouped, across, strips):
    """Re-lay the plain straight Sets of one direction at the pitch of the strip each row falls in."""
    from nosa_utils import mesh_rules
    new_sets, bars = [], list(grouped.get('bars') or [])
    for st in grouped.get('sets') or []:
        rows = _set_rows(DB, st)
        if rows is None:
            new_sets.append(st)
            continue
        curve, n, count, pitch = rows
        c0 = (curve.GetEndPoint(0).X, curve.GetEndPoint(0).Y)[across] * _MM_PER_FT
        c1 = c0 + (n.X, n.Y)[across] * (count - 1) * pitch
        axis = DB.XYZ.BasisX if across == 0 else DB.XYZ.BasisY
        for x0, q, k in mesh_rules.strip_rows_mm(c0, c1, strips):
            moved = curve.CreateTransformed(DB.Transform.CreateTranslation(axis.Multiply((x0 - c0) / _MM_PER_FT)))
            if k > 1:
                piece = dict((key, v) for key, v in st.items() if key != 'materialized_bars')
                piece.update({'curves': [moved], 'normal': axis, 'spacing_mm': q + 0.01,
                              'array_length_mm': (k - 1) * q})
                new_sets.append(piece)
            else:
                bars.append({'curves': [moved], 'normal': st['normal']})
    grouped['sets'], grouped['bars'] = new_sets, bars


def _flat_slab(doc, DB, mats, bounds_mm, bottom_z_ft, max_pitch_mm):
    """
    IStructE SMDSC 4th ed. 6.2 / Fig. 6.6 / Table 6.2 (user option): over the columns standing under the slab, each mat
    direction re-laid in column and middle strips at its share of the user's average pitch (top 75 % in the
    column strip, 2/3 of that in its central half; bottom 55 %). mats: [(mat dict, is top, pitch)].
    Returns (notes, column lines x, column lines y).
    """
    from nosa_utils import mesh_rules
    xmin, xmax, ymin, ymax = bounds_mm
    cols = _slab_columns_mm(doc, DB, bounds_mm, bottom_z_ft)
    if not cols:
        return [u'flat slab strips: no column found under the slab - the mats stay uniform.'], [], []
    xs = _merge_lines([c[0] for c in cols])
    ys = _merge_lines([c[1] for c in cols])
    spans = [b - a for line in (xs, ys) for a, b in zip(line, line[1:])]
    short = min(spans) if spans else min(xmax - xmin, ymax - ymin)
    notes = [u'flat slab: {} column(s), column strips {:.0f} mm wide (half the {:.0f} mm shorter panel), '
             u'pitches from the averages given by SMDSC 4th ed. 6.2.2.9.'.format(len(cols), short / 2.0, short)]
    for mat, top, pitch in mats:
        if mat is None or not pitch:
            continue
        for key, across, lines, lo, hi in ((u'along_x', 1, ys, ymin, ymax), (u'along_y', 0, xs, xmin, xmax)):
            strips = mesh_rules.flat_slab_strips_mm(lo, hi, lines, short, pitch, top=top,
                                                    max_pitch_mm=max_pitch_mm)
            _restrip(DB, mat.get(key) or {}, across, strips)
            if not top:
                p_col = min(q for a, b, q in strips)
                thin = [c for c in cols if min(c[2], c[3]) / p_col < 2.0]
                if thin:
                    notes.append(u'flat slab: {} column(s) narrower than two bottom bars at {:.0f} mm - SMDSC '
                                 u'asks for at least two bottom bars through each column.'.format(len(thin), p_col))
    return notes, xs, ys


def _alternate_bottom(doc, DB, bottom_mat, bounds_mm, bottom_z_ft, laps_mm, extra=((), ())):
    """
    IStructE SMDSC 4th ed. MD S1 (user option): the bottom bars of a continuous slab 0.8 x span + 0.5 x tension lap,
    every other bar reversed, over the walls and beams under the slab (and the column lines of a flat slab).
    Returns notes.
    """
    from nosa_utils import mesh_rules
    xmin, xmax, ymin, ymax = bounds_mm
    sup_x, sup_y = _slab_supports_mm(doc, DB, bounds_mm, bottom_z_ft)
    sup_x, sup_y = list(sup_x) + list(extra[0]), list(sup_y) + list(extra[1])
    done = 0
    for key, along, sups, lap, lo, hi in ((u'along_x', 0, sup_x, laps_mm[0], xmin, xmax),
                                          (u'along_y', 1, sup_y, laps_mm[1], ymin, ymax)):
        odd, even = mesh_rules.alternate_bottom_mm(lo, hi, sups, lap)
        grouped = bottom_mat.get(key) or {}
        if not odd:
            continue
        new_sets, bars = [], list(grouped.get('bars') or [])
        for st in grouped.get('sets') or []:
            rows = _set_rows(DB, st)
            if rows is None:
                new_sets.append(st)
                continue
            curve, n, count, pitch = rows
            p, q = curve.GetEndPoint(0), curve.GetEndPoint(1)
            l0, l1 = sorted(((p.X, p.Y)[along] * _MM_PER_FT, (q.X, q.Y)[along] * _MM_PER_FT))
            for parity, pieces in ((0, odd), (1, even)):
                k = len(range(parity, count, 2))
                if not k:
                    continue
                base = p + n.Multiply(parity * pitch / _MM_PER_FT)
                for a, b in pieces:
                    a, b = max(a, l0), min(b, l1)
                    if b - a < 100.0:
                        continue
                    if along == 0:
                        line = DB.Line.CreateBound(DB.XYZ(a / _MM_PER_FT, base.Y, base.Z),
                                                   DB.XYZ(b / _MM_PER_FT, base.Y, base.Z))
                    else:
                        line = DB.Line.CreateBound(DB.XYZ(base.X, a / _MM_PER_FT, base.Z),
                                                   DB.XYZ(base.X, b / _MM_PER_FT, base.Z))
                    if k > 1:
                        piece = dict((key2, v) for key2, v in st.items() if key2 != 'materialized_bars')
                        piece.update({'curves': [line], 'spacing_mm': 2.0 * pitch + 0.01,
                                      'array_length_mm': (k - 1) * 2.0 * pitch})
                        new_sets.append(piece)
                    else:
                        bars.append({'curves': [line], 'normal': st['normal']})
            done += 1
        grouped['sets'], grouped['bars'] = new_sets, bars
    if not done:
        return [u'bottom bars 0.8 x span: no interior wall, beam or column line under the slab - the bottom mat '
                u'stays continuous.']
    return [u'bottom bars 0.8 x span + 0.5 lap, alternately reversed over {} support line(s) (SMDSC 4th ed. MD S1).'.format(
        len(sup_x) + len(sup_y))]


def _top_over_supports(doc, DB, top_mat, bounds_mm, bottom_z_ft, lbd_mm=(0.0, 0.0)):
    """
    IStructE SMDSC 4th ed. MD S1 (user option): the top mat only over the supports — the bars across a
    support reach 0.3 x clear span, or l_bd (lbd_mm: the x and y bars) if greater, past its faces (to the
    edge past the end supports), the bars along it stay in that band. Plain straight Sets and bars only;
    the mat dict changes in place.
    """
    from nosa_utils import mesh_rules
    xmin, xmax, ymin, ymax = bounds_mm
    widths = ({}, {})
    sup_x, sup_y = _slab_supports_mm(doc, DB, bounds_mm, bottom_z_ft, widths=widths)
    if not sup_x and not sup_y:
        return [u'top bars over supports: no wall or beam along X/Y found under the slab — the full '
                u'top mat is kept.']
    x_bands = mesh_rules.support_strips_mm(sup_x, xmin, xmax, widths_mm=widths[0], lbd_mm=lbd_mm[0])
    y_bands = mesh_rules.support_strips_mm(sup_y, ymin, ymax, widths_mm=widths[1], lbd_mm=lbd_mm[1])
    kept_whole = 0
    for key, along, main_bands, dist_bands in ((u'along_x', 0, x_bands, y_bands),
                                               (u'along_y', 1, y_bands, x_bands)):
        grouped = top_mat.get(key) or {}
        new_sets, new_bars = [], []

        def _clip(line, k_shift):
            p, q = line.GetEndPoint(0), line.GetEndPoint(1)
            lo, hi = sorted(((p.X, p.Y)[along] * _MM_PER_FT, (q.X, q.Y)[along] * _MM_PER_FT))
            out = []
            for a, b in main_bands:
                s0, s1 = max(lo, a), min(hi, b)
                if s1 - s0 < 100.0:
                    continue
                if along == 0:
                    out.append(DB.Line.CreateBound(DB.XYZ(s0 / _MM_PER_FT, p.Y, p.Z), DB.XYZ(s1 / _MM_PER_FT, p.Y, p.Z)))
                else:
                    out.append(DB.Line.CreateBound(DB.XYZ(p.X, s0 / _MM_PER_FT, p.Z), DB.XYZ(p.X, s1 / _MM_PER_FT, p.Z)))
            return [c.CreateTransformed(k_shift) for c in out]

        for st in grouped.get('sets') or []:
            curves = st['curves']
            spacing, length = st.get('spacing_mm') or 0.0, st.get('array_length_mm') or 0.0
            if len(curves) != 1 or not isinstance(curves[0], DB.Line) or spacing <= 0.0:
                new_sets.append(st)
                kept_whole += 1
                continue
            n = st['normal'].Normalize()
            count = int(math.ceil(length / spacing - 1e-6)) + 1 if length > 0 else 1
            pitch = length / (count - 1) if count > 1 else 0.0
            start = curves[0].GetEndPoint(0)
            t0 = (start.X * n.X + start.Y * n.Y) * _MM_PER_FT
            sign = n.X + n.Y                 # +1 / -1 along the row axis
            bands_t = [tuple(sorted((sign * a, sign * b))) for a, b in dist_bands]
            for inside, k0, k1 in mesh_rules.row_runs(t0, pitch, count, bands_t):
                shift = DB.Transform.CreateTranslation(n.Multiply(k0 * pitch / _MM_PER_FT))
                pieces = [curves[0].CreateTransformed(shift)] if inside else _clip(curves[0], shift)
                for c in pieces:
                    if k1 > k0:
                        piece = dict((k, v) for k, v in st.items() if k != 'materialized_bars')
                        piece.update({'curves': [c], 'spacing_mm': pitch + 0.01,
                                      'array_length_mm': (k1 - k0) * pitch})
                        new_sets.append(piece)
                    else:
                        new_bars.append({'curves': [c], 'normal': st['normal']})
        for bar in grouped.get('bars') or []:
            curves = bar['curves']
            if len(curves) != 1 or not isinstance(curves[0], DB.Line):
                new_bars.append(bar)
                continue
            p = curves[0].GetEndPoint(0)
            row = (p.Y, p.X)[along] * _MM_PER_FT
            if any(a <= row <= b for a, b in dist_bands):
                new_bars.append(bar)
            else:
                new_bars.extend(dict(bar, curves=[c]) for c in _clip(curves[0], DB.Transform.Identity))
        grouped['sets'], grouped['bars'] = new_sets, new_bars
    notes = [u'top bars over {} support line(s) only, 0.3 x span either side (SMDSC 4th ed. MD S1/MD S2); the bottom '
             u'mat stays continuous.'.format(len(sup_x) + len(sup_y))]
    if kept_whole:
        notes.append(u'top bars over supports: {} set(s) with legs kept whole.'.format(kept_whole))
    return notes


def _corner_torsion(DB, raw_outer, side_cover_mm, top_z_ft, cover_mm, dia_x, dia_y, spacing,
                    top_dia_x, top_dia_y, top_spacing, top_cover_mm):
    """
    IStructE SMDSC 4th ed. Fig. 6.7 / EC2 9.3.1.3 (corners held down, user option): over a fifth of the
    shorter span from every outer right-angled corner, extra top bars in both directions so the
    top holds 3/4 of the bottom steel; the bottom mat already runs through the corner. Placed
    under the top mat (or at the top cover without one). Returns ([(layer, dia, grouped)], notes).
    """
    from nosa_utils import mesh_rules
    xs = [p[0] for p in raw_outer]
    ys = [p[1] for p in raw_outer]
    reach = mesh_rules.TORSION_REACH * min(max(xs) - min(xs), max(ys) - min(ys))
    corners = mesh_rules.slab_corners(raw_outer)
    notes = []
    groups = {}
    if top_dia_x:
        z_top = top_z_ft - (top_cover_mm + top_dia_x + top_dia_y) / _MM_PER_FT
    else:
        z_top = top_z_ft - cover_mm / _MM_PER_FT
    z_x = z_top - dia_x / 2.0 / _MM_PER_FT
    z_y = z_top - (dia_x + dia_y / 2.0) / _MM_PER_FT
    for axis, dia, top_dia, z in ((u'x', dia_x, top_dia_x, z_x), (u'y', dia_y, top_dia_y, z_y)):
        pitch = mesh_rules.torsion_extra_spacing_mm(dia, spacing, top_dia, top_spacing)
        if pitch is None:
            notes.append(u'corner torsion: the top {} bars already give 3/4 of the bottom ones — no extra '
                         u'corner bars (SMDSC 4th ed. Fig. 6.7).'.format(axis.upper()))
            continue
        inset = side_cover_mm + dia / 2.0
        if reach - inset < pitch:
            continue
        span = pitch * math.floor((reach - inset) / pitch + 1e-9)
        for cx, cy, dx, dy in corners:
            if axis == u'x':      # bars along X, spread along Y away from the corner
                p = DB.XYZ((cx + dx * inset) / _MM_PER_FT, (cy + dy * inset) / _MM_PER_FT, z)
                q = DB.XYZ((cx + dx * reach) / _MM_PER_FT, (cy + dy * inset) / _MM_PER_FT, z)
                normal = DB.XYZ(0.0, dy, 0.0)
            else:
                p = DB.XYZ((cx + dx * inset) / _MM_PER_FT, (cy + dy * inset) / _MM_PER_FT, z)
                q = DB.XYZ((cx + dx * inset) / _MM_PER_FT, (cy + dy * reach) / _MM_PER_FT, z)
                normal = DB.XYZ(dx, 0.0, 0.0)
            groups.setdefault((u'torsion_top', dia), {'sets': [], 'bars': []})['sets'].append({
                'curves': [DB.Line.CreateBound(p, q)], 'normal': normal, 'spacing_mm': pitch + 0.01,
                'array_length_mm': span, 'label': u'Floor Corner Torsion Bar'})
    n_vertices = len(raw_outer) - (1 if raw_outer and raw_outer[0] == raw_outer[-1] else 0)
    if corners and len(corners) < n_vertices:
        notes.append(u'corner torsion: only the {} right-angled outer corner(s) along X/Y get bars — detail '
                     u'any other held-down corner by hand.'.format(len(corners)))
    return [(layer, dia, g) for (layer, dia), g in sorted(groups.items())], notes


from nosa_utils.mesh_rules import TRIMMER_CLEAR_MM, clear_of_rows  # noqa: E402,F401 (shared with the walls)


def _hole_trimmers(DB, raw_holes, bounds_mm, side_cover_mm, ubar_dia_mm, mats, depth_mm, diagonals,
                   lbd_mm=lambda dia, top: 45.0 * dia):
    """
    IStructE SMDSC 4th ed. 6.2.2.12: each hole over 150 mm is trimmed on all sides with bars of the
    area the hole cuts, half each side, reaching their tension anchorage past it (450 min.) — in the bottom
    mat, and in the top one too over 500 mm. mats: [(layer, dia_x, dia_y, spacing, z_x_ft, z_y_ft)], bottom
    first. lbd_mm(dia, top): the project's tension anchorage of a bar of that size in that mat.
    Returns ([(layer, dia_mm, {'sets', 'bars'})], notes).
    """
    from nosa_utils import mesh_rules
    xmin, xmax, ymin, ymax = bounds_mm
    groups, notes = {}, []
    for hole in raw_holes:
        x0, x1, y0, y1 = _hole_bbox(hole)
        kind = mesh_rules.slab_hole_class(x1 - x0, y1 - y0)
        if kind == u'design':
            notes.append(u'opening {:.0f} x {:.0f} mm is over 1000 mm: SMDSC 4th ed. 6.2 leaves its trimming to the '
                         u'design — bottom trimmers added, check them.'.format(x1 - x0, y1 - y0))
        elif kind == u'both' and depth_mm > 250.0 and not diagonals:
            notes.append(u'opening {:.0f} x {:.0f} mm in a {:.0f} mm slab: SMDSC 4th ed. 6.2 suggests diagonal bars '
                         u'top and bottom (tick Opening Diagonals).'.format(x1 - x0, y1 - y0, depth_mm))
        for k, (layer, dia_x, dia_y, spacing, z_x, z_y) in enumerate(mats):
            if k > 0 and kind == u'bottom':
                continue
            for axis, dia, z in ((u'x', dia_x, z_x), (u'y', dia_y, z_y)):
                if axis == u'x':          # bars along X, cut over the hole's Y extent
                    lo, hi, c0, c1, b0, b1 = x0, x1, y0, y1, xmin, xmax
                else:
                    lo, hi, c0, c1, b0, b1 = y0, y1, x0, x1, ymin, ymax
                n = mesh_rules.trimmers_per_side(c1 - c0, spacing)
                pitch = max(50.0, 3.0 * dia)
                anchor = mesh_rules.trimmer_reach_mm(lbd_mm(dia, k > 0))
                s0 = max(lo - anchor, b0 + dia / 2.0)
                s1 = min(hi + anchor, b1 - dia / 2.0)
                first = side_cover_mm + ubar_dia_mm + dia / 2.0
                lim0, lim1 = (ymin, ymax) if axis == u'x' else (xmin, xmax)
                other = dia_y if axis == u'x' else dia_x
                rows = exact_spaced_mm(lim0 + other / 2.0, lim1 - other / 2.0, spacing)
                for edge, sign in ((c0, -1.0), (c1, 1.0)):
                    across = clear_of_rows([edge + sign * (first + j * pitch) for j in range(n)], rows, dia, dia,
                                           sign)
                    lim0, lim1 = (ymin, ymax) if axis == u'x' else (xmin, xmax)
                    across = [a for a in across if lim0 + dia / 2.0 <= a <= lim1 - dia / 2.0]
                    if not across or s1 - s0 < 100.0:
                        continue
                    if axis == u'x':
                        p, q = DB.XYZ(s0 / _MM_PER_FT, across[0] / _MM_PER_FT, z), \
                            DB.XYZ(s1 / _MM_PER_FT, across[0] / _MM_PER_FT, z)
                        normal = DB.XYZ(0.0, sign, 0.0)
                    else:
                        p, q = DB.XYZ(across[0] / _MM_PER_FT, s0 / _MM_PER_FT, z), \
                            DB.XYZ(across[0] / _MM_PER_FT, s1 / _MM_PER_FT, z)
                        normal = DB.XYZ(sign, 0.0, 0.0)
                    grouped = groups.setdefault((layer, dia), {'sets': [], 'bars': []})
                    curves = [DB.Line.CreateBound(p, q)]
                    steps = [abs(b - a) for a, b in zip(across, across[1:])]
                    if steps and any(abs(t - pitch) > 0.5 for t in steps):
                        # placed one by one between the mat rows (clear_of_rows' last resort): loose bars
                        for a in across:
                            shift = DB.XYZ(0.0, (a - across[0]) / _MM_PER_FT, 0.0) if axis == u'x' else                                 DB.XYZ((a - across[0]) / _MM_PER_FT, 0.0, 0.0)
                            grouped['bars'].append({'curves': [DB.Line.CreateBound(p + shift, q + shift)],
                                                    'normal': normal, 'label': u'Floor Opening Trimmer'})
                    elif len(across) > 1:
                        grouped['sets'].append({'curves': curves, 'normal': normal, 'spacing_mm': pitch + 0.01,
                                                'array_length_mm': pitch * (len(across) - 1),
                                                'label': u'Floor Opening Trimmer'})
                    else:
                        grouped['bars'].append({'curves': curves, 'normal': normal,
                                                'label': u'Floor Opening Trimmer'})
    return [(layer, dia, g) for (layer, dia), g in sorted(groups.items())], notes


def _mm_depth(footing_mod, cover_mgr, bottom_z_ft):
    top_face = footing_mod.get_footing_top_face(cover_mgr)
    return (top_face.origin.Z - bottom_z_ft) * _MM_PER_FT if top_face is not None else 0.0


def _hole_bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), max(xs), min(ys), max(ys)


def _segments_cross(a, b):
    """Two plan segments ((x, y), (x, y)) crossing each other (not merely touching at an end)."""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2 = side(a[0], a[1], b[0]), side(a[0], a[1], b[1])
    d3, d4 = side(b[0], b[1], a[0]), side(b[0], b[1], a[1])
    return d1 * d2 < 0.0 and d3 * d4 < 0.0


def diagonal_levels(segments):
    """
    0 or 1 for each corner diagonal: one crossing a diagonal already at level 0 goes up a bar size, so the
    diagonals of neighbouring corners cross in contact instead of through each other (QA 2026-10-17, S10).
    """
    levels = []
    for i, seg in enumerate(segments):
        clash = any(levels[j] == 0 and _segments_cross(seg, segments[j]) for j in range(i))
        levels.append(1 if clash else 0)
    return levels


def _diagonal_bars(engine, DB, segments, z_ft, step_ft=0.0):
    bars = []
    for ((x0, y0), (x1, y1)), level in zip(segments, diagonal_levels(segments)):
        z = z_ft + level * step_ft
        p0 = DB.XYZ(x0 / _MM_PER_FT, y0 / _MM_PER_FT, z)
        p1 = DB.XYZ(x1 / _MM_PER_FT, y1 / _MM_PER_FT, z)
        direction = (p1 - p0).Normalize()
        bars.append({'curves': [DB.Line.CreateBound(p0, p1)],
                     'normal': engine.compute_vertical_hook_plane_normal(direction),
                     'is_hole': True})
    return {'sets': [], 'bars': bars}


def _governing_side_cover_mm(doc, DB, engine, host, own_mm):
    """The slab's side cover raised to the governing cover of the walls, beams and columns it touches."""
    from nosa_utils import cover_rules
    try:
        bb = host.get_BoundingBox(None)
        pad = 50.0 / 304.8
        near = DB.BoundingBoxIntersectsFilter(DB.Outline(bb.Min - DB.XYZ(pad, pad, pad), bb.Max + DB.XYZ(pad, pad, pad)))
    except Exception:
        return own_mm
    best = own_mm
    try:
        # one collector for the three categories: the max below does not depend on the order
        from System.Collections.Generic import List
        cats = List[DB.BuiltInCategory]([getattr(DB.BuiltInCategory, name) for name in
                                         ('OST_Walls', 'OST_StructuralFraming', 'OST_StructuralColumns')])
        found = DB.FilteredElementCollector(doc).WherePasses(DB.ElementMulticategoryFilter(cats)) \
            .WhereElementIsNotElementType().WherePasses(near)
    except Exception:
        return best
    for e in found:
        # at the slab's edge only: a wall or column inside its outline is under it, not at an edge
        eb = e.get_BoundingBox(None)
        if eb is None or not (eb.Min.X <= bb.Min.X + pad or eb.Max.X >= bb.Max.X - pad or
                              eb.Min.Y <= bb.Min.Y + pad or eb.Max.Y >= bb.Max.Y - pad):
            continue
        try:
            theirs = engine.get_native_cover_mm(doc, e, u'Exterior', own_mm)
        except Exception:
            continue
        best = max(best, cover_rules.governing_cover('slab', own_mm, cover_rules.kind_of(e), theirs))
    return best


def _floor_outline(topo, footing_mod, cover_mgr):
    """Bottom face, raw outer loop, kept holes and the count of ignored small holes."""
    bottom_face = footing_mod.get_footing_bottom_face(cover_mgr)
    if bottom_face is None:
        raise ValueError(u'Could not find a clearly downward-facing bottom face on this floor.')

    raw_loops = topo.extract_loops_mm(bottom_face.face)
    raw_outer, raw_holes, n_small_holes = topo.classify_loops(raw_loops)
    # IStructE SMDSC 4th ed. 6.2: holes with sides of 150 mm or less are ignored, the bars run through
    from nosa_utils import mesh_rules
    kept_holes = []
    for hole in raw_holes:
        hx0, hx1, hy0, hy1 = topo.polygon_bbox_mm(hole)
        if mesh_rules.slab_hole_class(hx1 - hx0, hy1 - hy0) == u'ignore':
            n_small_holes += 1
        else:
            kept_holes.append(hole)
    raw_holes = kept_holes
    return bottom_face, raw_outer, raw_holes, n_small_holes


def _closure_leg_lengths(footing_mod, include_top_mat, top_z_ft, bottom_z_ft,
                         x_anchor_ubar_dia_mm, x_anchor_ubar_spacing_mm,
                         y_anchor_ubar_dia_mm, y_anchor_ubar_spacing_mm, std):
    """Edge U-bar leg lengths (x, y), after checking the closure U-bar arguments."""
    if not include_top_mat:
        raise ValueError(u'Perimeter Closure U-Bars require Include Top '
                          u'Reinforcement Mat to also be checked — the closure '
                          u'bars anchor between the bottom and top mats.')
    if None in (x_anchor_ubar_dia_mm, x_anchor_ubar_spacing_mm,
                y_anchor_ubar_dia_mm, y_anchor_ubar_spacing_mm):
        raise ValueError(u'include_perimeter_closure_ubars requires '
                          u'x_anchor_ubar_dia_mm, x_anchor_ubar_spacing_mm, '
                          u'y_anchor_ubar_dia_mm and y_anchor_ubar_spacing_mm '
                          u'to all be given.')
    # Edge U-bar legs lap with the mat bars (every bar at one section).
    good = footing_mod.good_bond_for_top_bars((top_z_ft - bottom_z_ft) * _MM_PER_FT)
    x_leg_mm = footing_mod.default_lap_mm(x_anchor_ubar_dia_mm, std=std, good_bond=good)
    y_leg_mm = footing_mod.default_lap_mm(y_anchor_ubar_dia_mm, std=std, good_bond=good)
    # Slab edge U-bars: legs of at least twice the slab depth (EC2 9.3.1.4,
    # IStructE SMDSC 4th ed. Fig. 6.8) — user decision 2026-09-30.
    two_h_mm = 2.0 * (top_z_ft - bottom_z_ft) * _MM_PER_FT
    x_leg_mm = max(x_leg_mm, two_h_mm)
    y_leg_mm = max(y_leg_mm, two_h_mm)
    return x_leg_mm, y_leg_mm


def _floor_side_cover_mm(doc, DB, engine, host, bottom_cover_mm):
    """The slab's lateral (plan) cover: its own Exterior cover, raised to the governing neighbour's."""
    # PHASE 3.5.8 item 1 FIX — the PLAN (X/Y) boundary offset is a
    # LATERAL cover, not the bottom/top mat's own Z-direction FACE
    # cover. Reusing bottom_cover_mm/top_cover_mm here (as before) drags
    # in whatever the user typed for the mat's vertical face cover,
    # which is a different, independent value from the slab's real side
    # cover — the reported "excessive gap" on perimeter closure U-bars.
    # Resolved instead from this floor's own native "Exterior" cover
    # (CLEAR_COVER_OTHER — same lookup already used for columns/
    # footings), falling back to bottom_cover_mm only if that native
    # parameter isn't set on this element. This affects BOTH the main
    # mat's own plan clipping AND the perimeter closure U-bars (they
    # already shared bottom_outer/bottom_holes) — a disclosed side
    # effect, and the correct one: the main bars should not run past the
    # slab's real side cover either.
    side_cover_mm = engine.get_native_cover_mm(doc, host, u'Exterior', default_mm=bottom_cover_mm)
    # where the slab meets walls, beams or columns their cover governs (T12.5, user 2026-10-18: foundation > wall
    # > column > beam > slab); one side cover serves the whole slab, so the larger, never less than its own
    side_cover_mm = _governing_side_cover_mm(doc, DB, engine, host, side_cover_mm)
    return side_cover_mm


def _bottom_mat_bars(topo, footing_mod, engine, DB, bottom_outer, bottom_holes, bounds_mm,
                     b1_z_ft, b2_z_ft, top_z_ft, bottom_cover_mm, top_cover_mm, include_top_mat,
                     bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm, bottom_hooks,
                     x_leg_mm, y_leg_mm, include_perimeter_closure_ubars,
                     max_stock_length_mm, std, stagger_laps):
    """Bottom mat bars (along X, along Y), checking room for full-depth legs when hooked."""
    xmin_mm, xmax_mm, ymin_mm, ymax_mm = bounds_mm
    bottom_target_z_ft = None
    if bottom_hooks:
        effective_top_cover_mm = top_cover_mm if include_top_mat else bottom_cover_mm
        bottom_target_z_ft = top_z_ft - effective_top_cover_mm / _MM_PER_FT
        if bottom_target_z_ft <= b1_z_ft:
            raise ValueError(u'No usable internal height for the bottom mat\'s '
                              u'full-depth U-bar legs — covers exceed this '
                              u'floor\'s thickness.')

    along_x_bottom = _build_direction_bars(
        topo, footing_mod, engine, DB, bottom_outer, bottom_holes, 'x',
        bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm,
        xmin_mm, xmax_mm, ymin_mm, ymax_mm, b1_z_ft, max_stock_length_mm,
        use_legs=bottom_hooks,
        leg_length_mm=(abs(bottom_target_z_ft - b1_z_ft) * _MM_PER_FT) if bottom_hooks else 0.0,
        leg_direction=DB.XYZ.BasisZ if bottom_hooks else None,
        narrow_threshold_mm=(2.0 * x_leg_mm) if include_perimeter_closure_ubars else None,
        std=std, stagger_laps=stagger_laps)
    along_y_bottom = _build_direction_bars(
        topo, footing_mod, engine, DB, bottom_outer, bottom_holes, 'y',
        bottom_dia_y_mm, bottom_dia_x_mm, bottom_spacing_mm,
        xmin_mm, xmax_mm, ymin_mm, ymax_mm, b2_z_ft, max_stock_length_mm,
        use_legs=bottom_hooks,
        leg_length_mm=(abs(bottom_target_z_ft - b2_z_ft) * _MM_PER_FT) if bottom_hooks else 0.0,
        leg_direction=DB.XYZ.BasisZ if bottom_hooks else None,
        narrow_threshold_mm=(2.0 * y_leg_mm) if include_perimeter_closure_ubars else None,
        std=std, stagger_laps=stagger_laps)
    return along_x_bottom, along_y_bottom


def _top_mat_bars(doc, topo, footing_mod, engine, DB, result, raw_outer, raw_holes, side_cover_mm,
                  z_extent_ft, top_z_ft, bottom_z_ft, bottom_cover_mm, top_cover_mm,
                  top_dia_x_mm, top_dia_y_mm, top_spacing_mm, top_hooks,
                  x_leg_mm, y_leg_mm, include_perimeter_closure_ubars,
                  max_stock_length_mm, std, stagger_laps, top_over_supports):
    """Top mat (and top-over-supports notes) into result; returns (t1_z_ft, t2_z_ft)."""
    top_outer = topo.offset_polygon_mm(raw_outer, side_cover_mm)
    top_holes = [topo.offset_polygon_mm(h, -side_cover_mm) for h in raw_holes]
    t1_z_ft = _clamp_z_to_solid_ft(
        top_z_ft - (top_cover_mm + top_dia_x_mm / 2.0) / _MM_PER_FT, z_extent_ft)
    t2_z_ft = _clamp_z_to_solid_ft(
        top_z_ft - (top_cover_mm + top_dia_x_mm + top_dia_y_mm / 2.0) / _MM_PER_FT, z_extent_ft)

    top_target_z_ft = None
    if top_hooks:
        top_target_z_ft = bottom_z_ft + bottom_cover_mm / _MM_PER_FT
        if top_target_z_ft >= t1_z_ft:
            raise ValueError(u'No usable internal height for the top mat\'s '
                              u'full-depth U-bar legs — covers exceed this '
                              u'floor\'s thickness.')

    # PHASE 2.6 FIX — row-scan bounds must come from THIS mat's own
    # offset polygon, not the bottom mat's: if top_cover_mm !=
    # bottom_cover_mm, bottom_outer's bbox is a different (wrong)
    # extent for the top mat's own material, which is exactly the
    # "scanning against the wrong polygon's Min/Max" failure mode
    # flagged live.
    top_xmin_mm, top_xmax_mm, top_ymin_mm, top_ymax_mm = topo.polygon_bbox_mm(top_outer)
    along_x_top = _build_direction_bars(
        topo, footing_mod, engine, DB, top_outer, top_holes, 'x',
        top_dia_x_mm, top_dia_y_mm, top_spacing_mm,
        top_xmin_mm, top_xmax_mm, top_ymin_mm, top_ymax_mm, t1_z_ft, max_stock_length_mm,
        use_legs=top_hooks,
        leg_length_mm=(abs(top_target_z_ft - t1_z_ft) * _MM_PER_FT) if top_hooks else 0.0,
        leg_direction=DB.XYZ.BasisZ.Multiply(-1.0) if top_hooks else None,
        narrow_threshold_mm=(2.0 * x_leg_mm) if include_perimeter_closure_ubars else None,
        std=std, stagger_laps=stagger_laps,
        good_bond=footing_mod.good_bond_for_top_bars((top_z_ft - bottom_z_ft) * _MM_PER_FT))
    along_y_top = _build_direction_bars(
        topo, footing_mod, engine, DB, top_outer, top_holes, 'y',
        top_dia_y_mm, top_dia_x_mm, top_spacing_mm,
        top_xmin_mm, top_xmax_mm, top_ymin_mm, top_ymax_mm, t2_z_ft, max_stock_length_mm,
        use_legs=top_hooks,
        leg_length_mm=(abs(top_target_z_ft - t2_z_ft) * _MM_PER_FT) if top_hooks else 0.0,
        leg_direction=DB.XYZ.BasisZ.Multiply(-1.0) if top_hooks else None,
        narrow_threshold_mm=(2.0 * y_leg_mm) if include_perimeter_closure_ubars else None,
        std=std, stagger_laps=stagger_laps,
        good_bond=footing_mod.good_bond_for_top_bars((top_z_ft - bottom_z_ft) * _MM_PER_FT))
    result['top_mat'] = {'along_x': along_x_top, 'along_y': along_y_top}
    if top_over_supports:
        result['top_notes'] = _top_over_supports(
            doc, DB, result['top_mat'], (top_xmin_mm, top_xmax_mm, top_ymin_mm, top_ymax_mm),
            bottom_z_ft, tuple(footing_mod.default_anchorage_length_mm(
                d, std=std, good_bond=footing_mod.good_bond_for_top_bars((top_z_ft - bottom_z_ft) * _MM_PER_FT))
                for d in (top_dia_x_mm, top_dia_y_mm)))
    return t1_z_ft, t2_z_ft


def _flat_slab_and_alternate(doc, DB, footing_mod, cover_mgr, result, bounds_mm, bottom_z_ft,
                             flat_slab, alternate_bottom, bottom_spacing_mm, top_spacing_mm,
                             bottom_dia_x_mm, bottom_dia_y_mm, std):
    """Flat-slab strips, then alternate bottom bars, their notes appended to result['top_notes']."""
    from nosa_utils import mesh_rules
    xmin_mm, xmax_mm, ymin_mm, ymax_mm = bounds_mm
    column_lines = ((), ())
    if flat_slab:
        notes, xs, ys = _flat_slab(
            doc, DB, [(result['bottom_mat'], False, bottom_spacing_mm),
                      (result['top_mat'], True, top_spacing_mm)],
            (xmin_mm, xmax_mm, ymin_mm, ymax_mm), bottom_z_ft,
            mesh_rules.slab_max_pitch_mm(_mm_depth(footing_mod, cover_mgr, bottom_z_ft)))
        column_lines = (xs, ys)
        result['top_notes'] = (result.get('top_notes') or []) + notes
    if alternate_bottom:
        laps = tuple(footing_mod.default_lap_mm(d, std=std, good_bond=True)
                     for d in (bottom_dia_x_mm, bottom_dia_y_mm))
        result['top_notes'] = (result.get('top_notes') or []) + _alternate_bottom(
            doc, DB, result['bottom_mat'], (xmin_mm, xmax_mm, ymin_mm, ymax_mm), bottom_z_ft, laps, column_lines)


def _closure_ubars_for_floor(topo, footing_mod, DB, raw_outer, raw_holes, bounds_mm, side_cover_mm,
                             bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm,
                             x_anchor_ubar_dia_mm, y_anchor_ubar_dia_mm,
                             x_leg_mm, x_anchor_ubar_spacing_mm, b1_z_ft, t1_z_ft,
                             y_leg_mm, y_anchor_ubar_spacing_mm, b2_z_ft, t2_z_ft):
    """Perimeter closure U-bars beside the bottom mat's rows, walked edge by edge."""
    xmin_mm, xmax_mm, ymin_mm, ymax_mm = bounds_mm
    # Closure U-bars sit at the ALREADY cover-offset boundary (bottom
    # mat's own offset polygons are the reference here, since a
    # closure bar's own diameter/cover is independent of the main
    # mat's) — walked EDGE BY EDGE now (Phase 3.5 item 5), not
    # derived from the main grid's scanline.
    rows = mat_rows_mm(xmin_mm, xmax_mm, ymin_mm, ymax_mm,
                       bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm, footing_mod)
    rows.update({'x_dia_mm': bottom_dia_x_mm, 'y_dia_mm': bottom_dia_y_mm,
                 'x_ubar_dia_mm': x_anchor_ubar_dia_mm, 'y_ubar_dia_mm': y_anchor_ubar_dia_mm})
    # The U-bar back's centreline sits at cover + radius: placed at the cover
    # line, Revit pushed Set bars in by d/2 (shortening their legs) but not
    # FreeForm bars, so skewed edges got longer legs and less cover.
    ubar_inset_mm = side_cover_mm + max(x_anchor_ubar_dia_mm, y_anchor_ubar_dia_mm) / 2.0
    ubar_outer = topo.offset_polygon_mm(raw_outer, ubar_inset_mm)
    ubar_holes = [topo.offset_polygon_mm(h, -ubar_inset_mm) for h in raw_holes]
    return _build_edge_ubars(
        topo, footing_mod, DB, ubar_outer, ubar_holes,
        x_leg_mm, x_anchor_ubar_spacing_mm, b1_z_ft, t1_z_ft,
        y_leg_mm, y_anchor_ubar_spacing_mm, b2_z_ft, t2_z_ft,
        raw_holes=raw_holes, mat_rows=rows)


def _hole_trimmers_for_floor(DB, footing_mod, cover_mgr, result, raw_holes, bounds_mm, side_cover_mm,
                             bottom_z_ft, top_z_ft, include_opening_diagonals,
                             include_perimeter_closure_ubars, include_top_mat,
                             x_anchor_ubar_dia_mm, y_anchor_ubar_dia_mm,
                             bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm, b1_z_ft, b2_z_ft,
                             top_dia_x_mm, top_dia_y_mm, top_spacing_mm, t1_z_ft, t2_z_ft, std):
    """Opening trimmers into result; returns the holes that get automatic corner diagonals."""
    from nosa_utils import mesh_rules
    xmin_mm, xmax_mm, ymin_mm, ymax_mm = bounds_mm
    # SMDSC 4th ed. 6.2 (vii): openings of 500-1000 mm in slabs over 250 mm get corner diagonals top and bottom
    auto_diagonal_holes = []
    if raw_holes and not include_opening_diagonals and _mm_depth(footing_mod, cover_mgr, bottom_z_ft) > 250.0:
        for hole in raw_holes:
            hx0, hx1, hy0, hy1 = _hole_bbox(hole)
            if mesh_rules.slab_hole_class(hx1 - hx0, hy1 - hy0) == u'both':
                auto_diagonal_holes.append(hole)
    if raw_holes:
        result['hole_trimmers'], result['hole_notes'] = _hole_trimmers(
            DB, raw_holes, (xmin_mm, xmax_mm, ymin_mm, ymax_mm), side_cover_mm,
            max(x_anchor_ubar_dia_mm or 0.0, y_anchor_ubar_dia_mm or 0.0) if include_perimeter_closure_ubars else 0.0,
            [(u'trimmer_bottom', bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm, b1_z_ft, b2_z_ft)]
            + ([(u'trimmer_top', top_dia_x_mm, top_dia_y_mm, top_spacing_mm, t1_z_ft, t2_z_ft)]
               if include_top_mat else []),
            (top_z_ft - bottom_z_ft) * _MM_PER_FT if top_z_ft is not None else 0.0,
            include_opening_diagonals or bool(auto_diagonal_holes),
            lambda dia, top: footing_mod.default_anchorage_length_mm(
                dia, std=std, good_bond=not top or footing_mod.good_bond_for_top_bars(
                    (top_z_ft - bottom_z_ft) * _MM_PER_FT if top_z_ft is not None else 0.0)))
    return auto_diagonal_holes


def _corner_torsion_for_floor(DB, footing_mod, cover_mgr, result, top_z_ft, raw_outer, side_cover_mm,
                              bottom_cover_mm, bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm,
                              include_top_mat, top_dia_x_mm, top_dia_y_mm, top_spacing_mm, top_cover_mm):
    """Corner torsion bars into result, fetching the top face itself if no mat needed it."""
    if top_z_ft is None:
        top_face = footing_mod.get_footing_top_face(cover_mgr)
        top_z_ft = top_face.origin.Z if top_face is not None else None
    if top_z_ft is not None:
        result['corner_torsion'], result['torsion_notes'] = _corner_torsion(
            DB, raw_outer, side_cover_mm, top_z_ft, bottom_cover_mm, bottom_dia_x_mm, bottom_dia_y_mm,
            bottom_spacing_mm, top_dia_x_mm if include_top_mat else None,
            top_dia_y_mm if include_top_mat else None, top_spacing_mm if include_top_mat else None,
            top_cover_mm if include_top_mat else None)


def _opening_diagonals_for_floor(engine, DB, topo, footing_mod, result, raw_holes, auto_diagonal_holes,
                                 bottom_outer, bottom_holes, side_cover_mm, include_opening_diagonals,
                                 opening_diagonal_dia_mm, include_top_mat, bottom_dia_x_mm,
                                 bottom_dia_y_mm, b2_z_ft, top_dia_y_mm, t2_z_ft, std):
    """Opening corner diagonals (requested or automatic) into result, bottom and, if room, top."""
    from nosa_utils import mesh_rules
    if include_opening_diagonals and not opening_diagonal_dia_mm:
        raise ValueError(u'include_opening_diagonals requires opening_diagonal_dia_mm.')
    dia = opening_diagonal_dia_mm if include_opening_diagonals else max(bottom_dia_x_mm, bottom_dia_y_mm)
    result['opening_diagonal_dia_mm'] = dia
    half_mm = mesh_rules.trimmer_reach_mm(footing_mod.default_anchorage_length_mm(dia, std=std))
    segments, n_skipped = opening_corner_diagonals_mm(
        topo, raw_holes if include_opening_diagonals else auto_diagonal_holes, bottom_outer, bottom_holes,
        side_cover_mm, dia, half_mm)
    if not include_opening_diagonals:
        result['hole_notes'] = (result.get('hole_notes') or []) + [
            u'{} opening(s) of 500-1000 mm in a slab over 250 mm: corner diagonals H{:.0f} added top and bottom '
            u'(SMDSC 4th ed. 6.2).'.format(len(auto_diagonal_holes), dia)]
    # Each diagonal sits on the inner face of its mat, clear of both layers.
    diag_bottom_z = b2_z_ft + (bottom_dia_y_mm + dia) / 2.0 / _MM_PER_FT
    step = dia / _MM_PER_FT
    diagonals = {'bottom': _diagonal_bars(engine, DB, segments, diag_bottom_z, step),
                 'top': None, 'n_skipped': n_skipped}
    if include_top_mat:
        diag_top_z = t2_z_ft - (top_dia_y_mm + dia) / 2.0 / _MM_PER_FT
        if diag_top_z - diag_bottom_z >= 3.0 * dia / _MM_PER_FT:     # room for both crossing levels
            diagonals['top'] = _diagonal_bars(engine, DB, segments, diag_top_z, -step)
    result['opening_diagonals'] = diagonals


def build_floor_reinforcement(doc, host,
                               bottom_cover_mm, bottom_dia_x_mm, bottom_dia_y_mm,
                               bottom_spacing_mm, bottom_hooks=False,
                               include_top_mat=False, top_cover_mm=None,
                               top_dia_x_mm=None, top_dia_y_mm=None,
                               top_spacing_mm=None, top_hooks=False,
                               include_perimeter_closure_ubars=False,
                               x_anchor_ubar_dia_mm=None, x_anchor_ubar_spacing_mm=None,
                               y_anchor_ubar_dia_mm=None, y_anchor_ubar_spacing_mm=None,
                               max_stock_length_mm=12000.0, std=None,
                               include_opening_diagonals=False, opening_diagonal_dia_mm=None,
                               stagger_laps=False, corner_torsion=False, top_over_supports=False,
                               flat_slab=False, alternate_bottom=False):
    """
    Phase 2.3 pipeline for one floor/slab host. See module docstring
    for the four hardening fixes over Phase 2.2. Real cover is applied
    ONCE, up front, as an actual polygon offset — the outer boundary
    shrunk inward by bottom_cover_mm (and, if a top mat's cover
    differs, that offset is recomputed per mat — see below), every
    large hole grown outward by the same — before any scanline
    clipping happens for either mat or the closure U-bars.

    Args:
        (unchanged from Phase 2.2 — see that revision's docstring for
        the full parameter list.)
        std (dict or None): PHASE F2.5 — a resolved nosa_utils.standards
                        profile, threaded into every
                        default_anchorage_length_mm call below (closure
                        U-bar legs and each main-mat direction's own
                        splice length via _build_direction_bars).
                        Omitting std (the default, None) reproduces
                        exactly this function's pre-F2.5 behaviour.

    Returns:
        {
          'bottom_mat': {'along_x': {'sets':[...],'bars':[...]},
                         'along_y': {'sets':[...],'bars':[...]}},
          'top_mat':    same shape, or None,
          'perimeter_closure_ubars': {
              'x_bars': {'sets':[...],'bars':[...]},
              'y_bars': {'sets':[...],'bars':[...]},
              'debug_failed_edges': [...],  # Phase 3.5.3 item 3
          } or None,
          'n_small_holes_ignored': int,
          'opening_diagonals': {'bottom': {...}, 'top': {...} or None,
                                'n_skipped': int} or None,
        }
        Each entry in 'sets' is ready for
        rebar_engine.RebarWrapper.create_rebar_set; each entry in
        'bars' is ready for .create_from_curves. Both carry an
        optional 'style' key ('StirrupTie' for a closed link, absent/
        None otherwise).

    Raises:
        ValueError: same conditions as Phase 2.2 (no usable bottom/top
        face or boundary loop, missing required top-mat/closure-ubar
        arguments, closure ubars requested without a top mat, or no
        positive usable height for full-depth legs).
    """
    engine = _ensure_engine()
    footing_mod = _ensure_footing_rebar()
    topo = _ensure_topology()
    DB = footing_mod.DB

    cover_mgr = engine.CoverGeometryManager(doc, host)
    z_extent_ft = _solid_z_extent_ft(cover_mgr.solid)
    bottom_face, raw_outer, raw_holes, n_small_holes = _floor_outline(topo, footing_mod, cover_mgr)
    bottom_z_ft = bottom_face.origin.Z

    if include_top_mat and None in (top_cover_mm, top_dia_x_mm, top_dia_y_mm, top_spacing_mm):
        raise ValueError(u'include_top_mat requires top_cover_mm, top_dia_x_mm, '
                          u'top_dia_y_mm and top_spacing_mm to all be given.')

    top_z_ft = None
    if include_top_mat or bottom_hooks:
        top_face = footing_mod.get_footing_top_face(cover_mgr)
        if top_face is None:
            raise ValueError(u'Could not find a clearly upward-facing top face on this floor.')
        top_z_ft = top_face.origin.Z

    # Perimeter Closure U-Bar leg lengths, resolved up front (Phase 2.4
    # item 3): the main grid needs these BEFORE it builds any bars, so
    # it can skip a narrow interval that's about to get a closed link
    # instead of a redundant straight bar there (see
    # _build_direction_bars' own narrow_threshold_mm docstring).
    x_leg_mm = y_leg_mm = None
    if include_perimeter_closure_ubars:
        x_leg_mm, y_leg_mm = _closure_leg_lengths(
            footing_mod, include_top_mat, top_z_ft, bottom_z_ft,
            x_anchor_ubar_dia_mm, x_anchor_ubar_spacing_mm,
            y_anchor_ubar_dia_mm, y_anchor_ubar_spacing_mm, std)

    side_cover_mm = _floor_side_cover_mm(doc, DB, engine, host, bottom_cover_mm)

    # Real cover, per mat — the bottom mat's own outer/hole polygons
    # (offset inward/outward by side_cover_mm) drive B1/B2; the top mat
    # gets its OWN offset pair only if it needs a different Z depth —
    # the plan (lateral) offset itself is shared, since a slab has one
    # side cover regardless of which mat is being clipped.
    bottom_outer = topo.offset_polygon_mm(raw_outer, side_cover_mm)
    bottom_holes = [topo.offset_polygon_mm(h, -side_cover_mm) for h in raw_holes]
    xmin_mm, xmax_mm, ymin_mm, ymax_mm = topo.polygon_bbox_mm(bottom_outer)
    bounds_mm = (xmin_mm, xmax_mm, ymin_mm, ymax_mm)

    # Bar centrelines: cover + radius (T2.10b — they were a radius too close).
    b1_z_ft = _clamp_z_to_solid_ft(
        bottom_z_ft + (bottom_cover_mm + bottom_dia_x_mm / 2.0) / _MM_PER_FT, z_extent_ft)
    b2_z_ft = _clamp_z_to_solid_ft(
        bottom_z_ft + (bottom_cover_mm + bottom_dia_x_mm + bottom_dia_y_mm / 2.0) / _MM_PER_FT,
        z_extent_ft)

    along_x_bottom, along_y_bottom = _bottom_mat_bars(
        topo, footing_mod, engine, DB, bottom_outer, bottom_holes, bounds_mm,
        b1_z_ft, b2_z_ft, top_z_ft, bottom_cover_mm, top_cover_mm, include_top_mat,
        bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm, bottom_hooks,
        x_leg_mm, y_leg_mm, include_perimeter_closure_ubars,
        max_stock_length_mm, std, stagger_laps)

    result = {
        'bottom_mat': {'along_x': along_x_bottom, 'along_y': along_y_bottom},
        'top_mat': None,
        'perimeter_closure_ubars': None,
        'n_small_holes_ignored': n_small_holes,
        'opening_diagonals': None,
    }

    t1_z_ft = t2_z_ft = None
    if include_top_mat:
        t1_z_ft, t2_z_ft = _top_mat_bars(
            doc, topo, footing_mod, engine, DB, result, raw_outer, raw_holes, side_cover_mm,
            z_extent_ft, top_z_ft, bottom_z_ft, bottom_cover_mm, top_cover_mm,
            top_dia_x_mm, top_dia_y_mm, top_spacing_mm, top_hooks,
            x_leg_mm, y_leg_mm, include_perimeter_closure_ubars,
            max_stock_length_mm, std, stagger_laps, top_over_supports)

    _flat_slab_and_alternate(doc, DB, footing_mod, cover_mgr, result, bounds_mm, bottom_z_ft,
                             flat_slab, alternate_bottom, bottom_spacing_mm, top_spacing_mm,
                             bottom_dia_x_mm, bottom_dia_y_mm, std)

    if include_perimeter_closure_ubars:
        result['perimeter_closure_ubars'] = _closure_ubars_for_floor(
            topo, footing_mod, DB, raw_outer, raw_holes, bounds_mm, side_cover_mm,
            bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm,
            x_anchor_ubar_dia_mm, y_anchor_ubar_dia_mm,
            x_leg_mm, x_anchor_ubar_spacing_mm, b1_z_ft, t1_z_ft,
            y_leg_mm, y_anchor_ubar_spacing_mm, b2_z_ft, t2_z_ft)

    auto_diagonal_holes = _hole_trimmers_for_floor(
        DB, footing_mod, cover_mgr, result, raw_holes, bounds_mm, side_cover_mm,
        bottom_z_ft, top_z_ft, include_opening_diagonals,
        include_perimeter_closure_ubars, include_top_mat,
        x_anchor_ubar_dia_mm, y_anchor_ubar_dia_mm,
        bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm, b1_z_ft, b2_z_ft,
        top_dia_x_mm, top_dia_y_mm, top_spacing_mm, t1_z_ft, t2_z_ft, std)

    if corner_torsion:
        _corner_torsion_for_floor(
            DB, footing_mod, cover_mgr, result, top_z_ft, raw_outer, side_cover_mm,
            bottom_cover_mm, bottom_dia_x_mm, bottom_dia_y_mm, bottom_spacing_mm,
            include_top_mat, top_dia_x_mm, top_dia_y_mm, top_spacing_mm, top_cover_mm)

    if (include_opening_diagonals and raw_holes) or auto_diagonal_holes:
        _opening_diagonals_for_floor(
            engine, DB, topo, footing_mod, result, raw_holes, auto_diagonal_holes,
            bottom_outer, bottom_holes, side_cover_mm, include_opening_diagonals,
            opening_diagonal_dia_mm, include_top_mat, bottom_dia_x_mm,
            bottom_dia_y_mm, b2_z_ft, top_dia_y_mm, t2_z_ft, std)

    # T8.58 (2026-10-25): a sloping slab's bars, worked out flat, lifted onto its faces (they were all left
    # level and 0 % inside the concrete)
    return _onto_slope(DB, result, bottom_face, footing_mod.get_footing_top_face(cover_mgr))


def _onto_slope(DB, result, bottom_face, top_face):
    """Every bar of a sloping slab on its faces, its sets spread in the slab's plane; a level slab as it is."""
    from nosa_utils import sloped

    def face(f):
        if f is None:
            return None
        return (f.origin.X, f.origin.Y, f.origin.Z), (f.normal.X, f.normal.Y, f.normal.Z)
    bottom, top = face(bottom_face), face(top_face)
    if not sloped.tilted(bottom) and (top is None or not sloped.tilted(top)):
        return result

    def pt(p):
        return DB.XYZ(*sloped.lift((p.X, p.Y, p.Z), bottom, top))

    def curve(c):
        if isinstance(c, DB.Line):
            return DB.Line.CreateBound(pt(c.GetEndPoint(0)), pt(c.GetEndPoint(1)))
        if isinstance(c, DB.Arc):
            return DB.Arc.Create(pt(c.GetEndPoint(0)), pt(c.GetEndPoint(1)), pt(c.Evaluate(0.5, True)))
        return c

    def face_of(p):
        below = p.Z - bottom[0][2]
        above = top[0][2] - p.Z if top is not None else None
        return top if above is not None and above < below else bottom

    def walk(o):
        if isinstance(o, DB.Curve):
            return curve(o)
        if isinstance(o, list):
            return [walk(x) for x in o]
        if isinstance(o, tuple):
            return tuple(walk(x) for x in o)
        if not isinstance(o, dict):
            return o
        out = dict((k, walk(v)) for k, v in o.items())
        flat = o.get('curves')
        if flat and isinstance(o.get('normal'), DB.XYZ) and ('spacing_mm' in o or 'array_length_mm' in o):
            first = out['curves'][0]
            d = (first.GetEndPoint(1) - first.GetEndPoint(0)).Normalize()
            n = o['normal']
            direction, k = sloped.set_direction((n.X, n.Y, n.Z), (d.X, d.Y, d.Z), face_of(flat[0].GetEndPoint(0)))
            out['normal'] = DB.XYZ(*direction)
            for key in ('spacing_mm', 'array_length_mm'):
                if o.get(key) is not None:
                    out[key] = o[key] * k
        return out
    return walk(result)
