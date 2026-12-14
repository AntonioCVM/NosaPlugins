# -*- coding: utf-8 -*-
import os
import sys
import traceback

from Autodesk.Revit import DB
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Collections.Generic import List
from nosa_utils.telemetry import log_swallowed
_LOG = u'waffleslab'

_PLUGIN_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
_ext_lib = os.path.abspath(os.path.join(os.path.dirname(__file__),
                                         '..', '..', '..', '..', '..', 'lib'))
if _ext_lib not in sys.path:
    sys.path.insert(0, _ext_lib)

from nosa_utils import geometry
from nosa_utils.json_io import read_json, write_json
from nosa_utils import unit_conversion as _uc10
from nosa_utils import transactions as nosa_tx  # T8.1: no Revit failure dialogs
from nosa_utils.revit_helpers import element_name
from nosa_utils.bootstrap import load_module

_geom = load_module('waffleslab_geometry',
                    os.path.join(os.path.dirname(__file__), 'waffle_geometry.py'))

MM_TO_FEET = _uc10.MM_TO_FT
FEET_TO_MM = _uc10.FT_TO_MM
_LOOP_TOL_FT = 1.0 * MM_TO_FEET
_ARC_TOL_FT = 0.5 * MM_TO_FEET
_TOUCH_EPS_FT = 0.01 * MM_TO_FEET

CONFIG_PATH = os.path.join(_PLUGIN_DIR, 'config.json')

DEFAULT_CONFIG = {
    'default_intereje': 800,
    'default_ancho_nervio': 120,
    'default_canto': 300,
    'default_losa': 50,
    'radio_macizado_factor': 1.5
}


def load_config(output):
    try:
        if os.path.exists(CONFIG_PATH):
            result = DEFAULT_CONFIG.copy()
            result.update(read_json(CONFIG_PATH))
            return result
    except (IOError, OSError, ValueError) as ex:
        output.print_md(u"⚠ Could not read config file, using defaults: {}".format(str(ex)))
    return DEFAULT_CONFIG.copy()


def save_config(config, output):
    try:
        write_json(CONFIG_PATH, config)
    except (IOError, OSError, TypeError, ValueError) as ex:
        output.print_md(u"⚠ Could not save config: {}".format(str(ex)))


RADIUS_FACTOR_MIN = 0.5
RADIUS_FACTOR_MAX = 5.0


def format_radius_factor(value):
    """The factor as the window shows it (1.5, 2, 1.75); the default when unreadable."""
    try:
        return u'{:g}'.format(float(value))
    except (TypeError, ValueError):
        return u'{:g}'.format(DEFAULT_CONFIG['radio_macizado_factor'])


def parse_radius_factor(text):
    """(factor, None) from the window's text, or (None, British English error message)."""
    raw = (text or u'').strip().replace(u',', u'.')
    try:
        factor = float(raw)
    except ValueError:
        return None, u'Solid zone radius factor must be a number, e.g. 1.5.'
    if not (RADIUS_FACTOR_MIN <= factor <= RADIUS_FACTOR_MAX):
        return None, u'Solid zone radius factor must be between {:g} and {:g}.'.format(
            RADIUS_FACTOR_MIN, RADIUS_FACTOR_MAX)
    return factor, None


def inline_preview_dims(spacing_text, rib_text):
    """(spacing_m, rib_m, None) for the window's sketch, or (None, None, British English hint)."""
    try:
        spacing = float((spacing_text or u'').strip().replace(u',', u'.'))
        rib = float((rib_text or u'').strip().replace(u',', u'.'))
    except ValueError:
        return None, None, u'Enter the rib spacing and rib width in mm to see the sketch.'
    if spacing < 100 or rib < 10:
        return None, None, u'Rib spacing from 100 mm and rib width from 10 mm to see the sketch.'
    if rib >= spacing:
        return None, None, u'Rib width must be less than rib spacing.'
    return spacing / 1000.0, rib / 1000.0, None


def validate_parameters(grid_spacing, rib_width, depth, topping_thickness):
    warnings = []

    if not (500 <= grid_spacing <= 1000):
        if grid_spacing <= 1500:
            warnings.append(u"Rib spacing {0} mm exceeds CTE limit (1000 mm) but within BS 8110".format(grid_spacing))
        else:
            return False, u"Rib spacing out of range (500–1500 mm)", warnings

    if rib_width < 100:
        return False, u"Rib width < 100 mm (below EHE-08)", warnings
    elif rib_width < 125:
        warnings.append(u"Rib width {0} mm < 125 mm (BS 8110 recommendation)".format(rib_width))

    if rib_width >= grid_spacing:
        return False, u"Rib width must be less than rib spacing", warnings

    if depth < 250:
        return False, u"Minimum total depth 250 mm", warnings

    if not (40 <= topping_thickness <= 100):
        return False, u"Compression slab thickness: 40–100 mm", warnings
    elif topping_thickness < 50:
        warnings.append(u"Compression slab {0} mm < 50 mm (BS 8110 minimum)".format(topping_thickness))

    if topping_thickness >= depth:
        return False, u"Compression slab must be thinner than total depth", warnings

    return True, u"Parameters valid (CTE / BS / IStructE compatible)", warnings


def calculate_distance_2d(point1, point2):
    return geometry.calculate_distance_2d(point1, point2)


def _curve_samples_xy(curve):
    pts = []
    try:
        if isinstance(curve, DB.Line):
            p0 = curve.GetEndPoint(0)
            p1 = curve.GetEndPoint(1)
            pts.append((p0.X, p0.Y))
            pts.append((p1.X, p1.Y))
        elif isinstance(curve, DB.Arc):
            radius = curve.Radius
            angle = curve.Length / radius if radius > 0 else 0.0
            steps = _geom.arc_steps(radius, angle, _ARC_TOL_FT)
            for k in range(steps + 1):
                t = float(k) / steps
                p = curve.Evaluate(t, True)
                pts.append((p.X, p.Y))
        else:
            try:
                for p in curve.Tessellate():
                    pts.append((p.X, p.Y))
            except Exception:
                log_swallowed(_LOG, u'_curve_samples_xy.Tessellate')
                pts = []
            if len(pts) < 2:
                p0 = curve.GetEndPoint(0)
                p1 = curve.GetEndPoint(1)
                pts = [(p0.X, p0.Y), (p1.X, p1.Y)]
    except Exception:
        log_swallowed(_LOG, u'_curve_samples_xy')
    return pts


def boundary_bbox_xy(boundary_curves):
    """Return (min_x, max_x, min_y, max_y) in feet over the sampled points of every curve."""
    xs = []
    ys = []
    for c in boundary_curves:
        pts = _curve_samples_xy(c)
        if not pts:
            p0 = c.GetEndPoint(0)
            p1 = c.GetEndPoint(1)
            pts = [(p0.X, p0.Y), (p1.X, p1.Y)]
        for x, y in pts:
            xs.append(x)
            ys.append(y)
    return min(xs), max(xs), min(ys), max(ys)


def _append_xy(poly, pts, tol):
    for p in pts:
        if poly and abs(poly[-1][0] - p[0]) <= tol and abs(poly[-1][1] - p[1]) <= tol:
            continue
        poly.append(p)


def build_boundary_loops(boundary_curves):
    """Chain the picked curves into an outer loop and openings; None if they do not close."""
    segments = []
    for c in boundary_curves:
        p0 = c.GetEndPoint(0)
        p1 = c.GetEndPoint(1)
        segments.append(((p0.X, p0.Y), (p1.X, p1.Y)))
    chained = _geom.chain_loops(segments, _LOOP_TOL_FT)
    if not chained:
        return None

    loops = []
    for chain in chained:
        curves = []
        poly = []
        for idx, is_reversed in chain:
            curve = boundary_curves[idx]
            if is_reversed:
                curve = curve.CreateReversed()
            curves.append(curve)
            _append_xy(poly, _curve_samples_xy(curve), _LOOP_TOL_FT)
        if (len(poly) > 1 and abs(poly[0][0] - poly[-1][0]) <= _LOOP_TOL_FT and
                abs(poly[0][1] - poly[-1][1]) <= _LOOP_TOL_FT):
            poly.pop()
        if len(poly) < 3:
            return None
        loops.append((curves, poly))

    outer_index = max(range(len(loops)),
                      key=lambda k: abs(_geom.polygon_area(loops[k][1])))
    holes = [loops[k] for k in range(len(loops)) if k != outer_index]
    return {
        'outer': loops[outer_index][0],
        'holes': [h[0] for h in holes],
        'outer_poly': loops[outer_index][1],
        'hole_polys': [h[1] for h in holes],
        'has_curves': any(not isinstance(c, DB.Line) for c in boundary_curves),
    }


def point_in_polygon_xy(x, y, poly):
    if not poly or len(poly) < 3:
        return True
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        denom = (yj - yi)
        if abs(denom) < 1e-18:
            j = i
            continue
        if (yi > y) != (yj > y):
            xinters = (xj - xi) * (y - yi) / denom + xi
            if x < xinters:
                inside = not inside
        j = i
    return inside


def get_element_center(element):
    return geometry.get_element_center(element)


def _get_element_name(element):
    try:
        return element.Name
    except Exception:
        log_swallowed(_LOG, u'_get_element_name')
    try:
        name_param = element.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        if name_param:
            return name_param.AsString()
    except Exception:
        log_swallowed(_LOG, u'_get_element_name')
    try:
        name_param = element.LookupParameter("Type Name")
        if name_param:
            return name_param.AsString()
    except Exception:
        log_swallowed(_LOG, u'_get_element_name')
    return "Unknown"


def get_structural_floor_type(doc, output):
    floor_types = DB.FilteredElementCollector(doc)\
        .OfClass(DB.FloorType)\
        .WhereElementIsElementType()\
        .ToElements()

    if not floor_types:
        raise Exception(
            u"No Floor Types found in project. "
            u"Please load a Floor Type family before creating waffle slab."
        )

    for ft in floor_types:
        try:
            name = _get_element_name(ft).lower()
            if any(keyword in name for keyword in ['rc', 'concrete', 'structural', 'losa', 'hormigon']):
                output.print_md(u"Using Floor Type: **{}**".format(_get_element_name(ft)))
                return ft
        except Exception:
            continue

    first_type = floor_types[0]
    output.print_md(u"Using Floor Type: **{}**".format(_get_element_name(first_type)))
    return first_type


def create_floor_type_with_thickness(doc, thickness_mm, type_name, output):
    try:
        base_type = get_structural_floor_type(doc, output)

        existing_types = DB.FilteredElementCollector(doc)\
            .OfClass(DB.FloorType)\
            .WhereElementIsElementType()\
            .ToElements()

        for ft in existing_types:
            try:
                if _get_element_name(ft) == type_name:
                    output.print_md(u"Using existing FloorType: **{}**".format(type_name))
                    return ft
            except Exception:
                continue

        new_type = base_type.Duplicate(type_name)
        if isinstance(new_type, DB.ElementId):
            new_type = doc.GetElement(new_type)

        material_id = DB.ElementId.InvalidElementId
        old_structure = new_type.GetCompoundStructure()
        if old_structure:
            material_id = old_structure.GetMaterialId(max(0, old_structure.StructuralMaterialIndex))
        if material_id == DB.ElementId.InvalidElementId:
            for mat in DB.FilteredElementCollector(doc).OfClass(DB.Material).ToElements():
                if any(k in _get_element_name(mat).lower() for k in ('concrete', 'hormigon', 'structural')):
                    material_id = mat.Id
                    break

        structure = DB.CompoundStructure.CreateSingleLayerCompoundStructure(
            DB.MaterialFunctionAssignment.Structure, thickness_mm * MM_TO_FEET, material_id)
        structure.StructuralMaterialIndex = 0
        if old_structure:
            structure.EndCap = old_structure.EndCap
        new_type.SetCompoundStructure(structure)

        output.print_md(u"Created FloorType: **{}** with {}mm thickness".format(type_name, thickness_mm))
        return new_type

    except Exception as e:
        output.print_md(u"⚠ Error creating custom floor type: {}".format(str(e)))
        return get_structural_floor_type(doc, output)


def resolve_slab_level(doc, elevation_ft):
    """Return the active view's level, else the nearest level at or below elevation_ft, else the closest."""
    try:
        gen_level = doc.ActiveView.GenLevel
    except AttributeError:
        gen_level = None
    if gen_level is not None:
        return gen_level

    levels = list(DB.FilteredElementCollector(doc)
                  .OfClass(DB.Level)
                  .WhereElementIsNotElementType()
                  .ToElements())
    if not levels:
        return None

    tolerance = 1.0 * MM_TO_FEET
    below = [lv for lv in levels if lv.Elevation <= elevation_ft + tolerance]
    if below:
        return max(below, key=lambda lv: lv.Elevation)
    return min(levels, key=lambda lv: abs(lv.Elevation - elevation_ft))


def _columns_in_extents(doc, min_x, max_x, min_y, max_y):
    """Structural columns whose location point lies within the extents plus 10 mm."""
    margin = 10 * MM_TO_FEET

    col_filter = DB.ElementCategoryFilter(DB.BuiltInCategory.OST_StructuralColumns)
    all_columns = DB.FilteredElementCollector(doc)\
        .WherePasses(col_filter)\
        .WhereElementIsNotElementType()

    columns = []
    for col in all_columns:
        if hasattr(col.Location, 'Point'):
            pt = col.Location.Point
            if (min_x - margin <= pt.X <= max_x + margin and
                min_y - margin <= pt.Y <= max_y + margin):
                columns.append(col)
    return columns


def _auto_zone_radius_ft(col, radius_factor):
    """Automatic solid-zone radius in feet: the larger column plan dimension times the factor."""
    bbox = col.get_BoundingBox(None)
    if bbox:
        width = abs(bbox.Max.X - bbox.Min.X)
        length = abs(bbox.Max.Y - bbox.Min.Y)
        dim_max = max(width, length)
        # an empty or hidden family reports a 0 x 0 box rather than none
        if dim_max >= MM_TO_FEET:
            return dim_max * radius_factor
    return _AUTO_ZONE_FALLBACK_MM * MM_TO_FEET


# solid-zone radius for a column whose size cannot be read
_AUTO_ZONE_FALLBACK_MM = 1200.0


def _void_layout_ft(grid_mm, rib_mm, has_curves):
    """Return (void_dim_mm, grid_ft, void_dim_ft, rib_ft, clearance_pad_ft) for plan_voids."""
    void_dim = grid_mm - rib_mm
    # sampled arcs may sit up to the chord tolerance inside the real curve
    clearance_pad = (_ARC_TOL_FT + _TOUCH_EPS_FT) if has_curves else 0.0
    return (void_dim, grid_mm * MM_TO_FEET, void_dim * MM_TO_FEET,
            rib_mm * MM_TO_FEET, clearance_pad)


def _plan_void_centres_ft(loops, min_x, max_x, min_y, max_y, grid_mm, rib_mm, zones):
    """Return (void_dim_mm, void_dim_ft, [(x, y)] in feet) with the layout shared by slab and preview."""
    void_dim, grid_ft, void_dim_ft, rib_ft, clearance_pad = _void_layout_ft(
        grid_mm, rib_mm, loops.get('has_curves'))
    # a clearance square exactly touching an edge is allowed (touch_eps)
    centres = _geom.plan_voids(loops['outer_poly'], loops['hole_polys'],
                               min_x, max_x, min_y, max_y,
                               grid_ft, void_dim_ft, rib_ft, clearance_pad,
                               _TOUCH_EPS_FT, zones)
    return void_dim, void_dim_ft, centres


def _openings_error(loops):
    """Text describing the first invalid opening, or None if all openings are valid."""
    outer_poly = loops['outer_poly']
    hole_polys = loops['hole_polys']
    for i, hole in enumerate(hole_polys):
        if not _geom.polygon_inside_polygon(hole, outer_poly):
            return u"Opening {} is not fully inside the slab boundary.".format(i + 1)
    for i in range(len(hole_polys)):
        for j in range(i + 1, len(hole_polys)):
            if _geom.polygons_overlap(hole_polys[i], hole_polys[j]):
                return (u"Openings {} and {} overlap or one is inside "
                        u"the other.".format(i + 1, j + 1))
    return None


class WaffleSlabBuilder:
    """Creates real waffle slab with Floor elements and openings"""

    def __init__(self, doc, params, output):
        self.grid_spacing = params['intereje']
        self.rib_width = params['ancho_nervio']
        self.total_depth = params['canto']
        self.topping_thickness = params['losa']
        self.params = params
        self.radius_factor = params.get('radio_macizado_factor', 1.5)

        self.doc = doc
        self.output = output
        self.columns = []
        self.solid_zones = []

        self.main_slab = None
        self.topping_slab = None
        self.openings_created = 0
        self.openings_failed = 0

    def detect_columns(self, boundary_curves):
        min_x, max_x, min_y, max_y = boundary_bbox_xy(boundary_curves)
        self.columns = _columns_in_extents(self.doc, min_x, max_x, min_y, max_y)
        return len(self.columns)

    def compute_solid_zones(self, mode='auto', global_radius=None, individual_radii=None):
        self.solid_zones = []

        for i, col in enumerate(self.columns):
            pt = col.Location.Point

            if mode == 'individual' and individual_radii and i in individual_radii:
                radius = individual_radii[i] * MM_TO_FEET
            elif mode == 'global' and global_radius:
                radius = global_radius * MM_TO_FEET
            else:
                radius = _auto_zone_radius_ft(col, self.radius_factor)

            self.solid_zones.append({
                'centro': pt,
                'radio': radius,
                'columna': col
            })

    def _zone_circles(self):
        """Solid zones as (cx, cy, radius) tuples in feet."""
        return [(z['centro'].X, z['centro'].Y, z['radio']) for z in self.solid_zones]

    def _boundary_curve_loops(self, loops):
        """Return a CurveLoop list: the outer boundary first, then one per opening."""
        curve_loops = List[DB.CurveLoop]()

        boundary_loop = DB.CurveLoop()
        for curve in loops['outer']:
            boundary_loop.Append(curve)
        if boundary_loop.IsOpen() or not boundary_loop.HasPlane():
            raise Exception("Boundary curves do not form a valid planar loop")
        curve_loops.Add(boundary_loop)

        for n, hole_curves in enumerate(loops['holes']):
            hole_loop = DB.CurveLoop()
            for curve in hole_curves:
                hole_loop.Append(curve)
            if hole_loop.IsOpen() or not hole_loop.HasPlane():
                raise Exception(
                    u"Opening {} curves do not form a valid planar loop".format(n + 1))
            curve_loops.Add(hole_loop)
        return curve_loops

    def create_slab_with_recesses(self, loops, void_positions, level, base_elevation):
        try:
            rib_height_mm = self.total_depth - self.topping_thickness
            floor_type = create_floor_type_with_thickness(
                self.doc, rib_height_mm, u"Waffle Ribs {}mm".format(rib_height_mm), self.output)

            if not floor_type:
                raise Exception("No valid floor type found")

            curve_loops = self._boundary_curve_loops(loops)

            self.output.print_md(u"Adding {} void loops to floor sketch...".format(len(void_positions)))

            voids_added = 0
            for void_pos in void_positions:
                void_loop = self.create_void_loop(void_pos['centro'], void_pos['dim_x'], void_pos['dim_y'])
                if void_loop:
                    try:
                        curve_loops.Add(void_loop)
                        voids_added += 1
                        self.openings_created += 1
                    except Exception as e:
                        self.openings_failed += 1
                        if self.openings_failed <= 3:
                            self.output.print_md(u"⚠ Failed to add void {}: {}".format(voids_added, str(e)))
                else:
                    self.openings_failed += 1

            self.output.print_md(u"Prepared {} void loops for the floor sketch".format(voids_added))

            if level is None:
                raise Exception("No host level for the floor")

            floor = DB.Floor.Create(self.doc, curve_loops, floor_type.Id, level.Id)

            if not floor:
                raise Exception("Floor.Create returned None")

            try:
                name_param = floor.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
                if name_param and not name_param.IsReadOnly:
                    name_param.Set("Waffle Slab")
            except Exception:
                log_swallowed(_LOG, u'WaffleSlabBuilder.create_slab_with_recesses')

            param_offset = floor.get_Parameter(DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM)
            if param_offset and not param_offset.IsReadOnly:
                # rib top sits under the compression slab
                param_offset.Set(base_elevation - level.Elevation - self.topping_thickness * MM_TO_FEET)

            try:
                structural_param = floor.get_Parameter(DB.BuiltInParameter.FLOOR_PARAM_IS_STRUCTURAL)
                if structural_param and not structural_param.IsReadOnly:
                    structural_param.Set(1)
            except Exception:
                log_swallowed(_LOG, u'WaffleSlabBuilder.create_slab_with_recesses')

            return floor

        except Exception as e:
            self.output.print_md(u"⚠ Error creating floor with voids: {}".format(str(e)))
            self.output.print_md(u"```\n{}\n```".format(traceback.format_exc()))
            return None

    def create_topping_slab(self, loops, level, base_elevation):
        try:
            floor_type_name = u"Compression Slab {}mm".format(self.topping_thickness)
            floor_type = create_floor_type_with_thickness(self.doc, self.topping_thickness, floor_type_name, self.output)

            if not floor_type:
                raise Exception("Could not create floor type for compression slab")

            curve_loops = self._boundary_curve_loops(loops)

            if level is None:
                raise Exception("No host level for the floor")

            floor = DB.Floor.Create(self.doc, curve_loops, floor_type.Id, level.Id)

            if not floor:
                raise Exception("Floor.Create returned None")

            try:
                name_param = floor.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
                if name_param and not name_param.IsReadOnly:
                    name_param.Set("Waffle Slab - Compression Layer")
            except Exception:
                log_swallowed(_LOG, u'WaffleSlabBuilder.create_topping_slab')

            offset_compression = base_elevation - level.Elevation

            param_offset = floor.get_Parameter(DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM)
            if param_offset and not param_offset.IsReadOnly:
                param_offset.Set(offset_compression)

            try:
                structural_param = floor.get_Parameter(DB.BuiltInParameter.FLOOR_PARAM_IS_STRUCTURAL)
                if structural_param and not structural_param.IsReadOnly:
                    structural_param.Set(1)
            except Exception:
                log_swallowed(_LOG, u'WaffleSlabBuilder.create_topping_slab')

            return floor

        except Exception as e:
            self.output.print_md(u"⚠ Error creating compression slab: {}".format(str(e)))
            self.output.print_md(u"```\n{}\n```".format(traceback.format_exc()))
            return None

    def create_void_loop(self, centre, dim_x, dim_y):
        try:
            dx = dim_x * MM_TO_FEET / 2.0
            dy = dim_y * MM_TO_FEET / 2.0

            z = centre.Z

            p1 = DB.XYZ(centre.X - dx, centre.Y - dy, z)
            p2 = DB.XYZ(centre.X + dx, centre.Y - dy, z)
            p3 = DB.XYZ(centre.X + dx, centre.Y + dy, z)
            p4 = DB.XYZ(centre.X - dx, centre.Y + dy, z)

            void_loop = DB.CurveLoop()
            void_loop.Append(DB.Line.CreateBound(p1, p4))
            void_loop.Append(DB.Line.CreateBound(p4, p3))
            void_loop.Append(DB.Line.CreateBound(p3, p2))
            void_loop.Append(DB.Line.CreateBound(p2, p1))

            if void_loop.IsOpen():
                return None

            if not void_loop.HasPlane():
                return None

            return void_loop

        except Exception as e:
            if self.openings_failed == 0:
                self.output.print_md(u"⚠ Void loop error: {}".format(str(e)))
            return None

    def _configure_solid_zones(self, boundary_curves):
        """Detect columns; use the zone choice made before the preview, else ask now."""
        num_cols = self.detect_columns(boundary_curves)

        zone_mode = self.params.get('zone_mode', 'auto')
        global_radius = self.params.get('zone_radius_mm')

        if zone_mode != 'skip':
            self.compute_solid_zones(mode=zone_mode, global_radius=global_radius)
            self.output.print_md(u"**Detected {} columns with solid zones ({})**".format(
                num_cols,
                "{}mm radius".format(global_radius) if zone_mode == 'global' else "automatic"
            ))
        else:
            self.output.print_md(u"**Detected {} columns (no solid zones)**".format(num_cols))

    def _boundary_extents(self, boundary_curves):
        """Return (min_x, max_x, min_y, max_y, elev_base): sampled-curve XY extents, lowest end-point Z."""
        points = []
        for c in boundary_curves:
            points.append(c.GetEndPoint(0))
            points.append(c.GetEndPoint(1))

        min_x, max_x, min_y, max_y = boundary_bbox_xy(boundary_curves)
        elev_base = min(p.Z for p in points)
        return min_x, max_x, min_y, max_y, elev_base

    def _resolve_host_level(self, level, elev_base):
        """Return the host level, or None after reporting that no level exists."""
        if not level:
            level = resolve_slab_level(self.doc, elev_base)
            if level is None:
                self.output.print_md(
                    u"❌ **Error**: No level found in the model to host the waffle slab.")
                return None
            if getattr(self.doc.ActiveView, 'GenLevel', None) is None:
                self.output.print_md(
                    u"Active view has no associated level — using level **{}**.".format(
                        element_name(level)))
        return level

    def _void_positions(self, loops, min_x, max_x, min_y, max_y, elev_base):
        """Return the void centres inside the boundary and outside solid zones."""
        self.output.print_md(u"Calculating waffle void positions...")

        void_dim, _void_dim_ft, centres = _plan_void_centres_ft(
            loops, min_x, max_x, min_y, max_y,
            self.grid_spacing, self.rib_width, self._zone_circles())

        void_positions = []
        for void_x, void_y in centres:
            void_positions.append({
                'centro': DB.XYZ(void_x, void_y, elev_base),
                'dim_x': void_dim,
                'dim_y': void_dim
            })

        self.output.print_md(u"Found {} void positions (inside boundary, excluding column zones)".format(len(void_positions)))
        return void_positions

    def _create_main_slab(self, loops, void_positions, level, elev_base):
        """Create the main waffle floor in its own transaction; False on failure."""
        self.output.print_md(u"Creating waffle slab floor with voids...")
        t1 = nosa_tx.guard(DB.Transaction(self.doc, u"NOSA — Waffle main slab"))
        t1.Start()
        try:
            self.main_slab = self.create_slab_with_recesses(
                loops,
                void_positions,
                level,
                elev_base
            )
            if not self.main_slab:
                raise Exception("Failed to create waffle slab floor")
            if t1.Commit() != DB.TransactionStatus.Committed:
                self.main_slab = None
                self.output.print_md(u"❌ **Error**: Revit rolled back the waffle slab floor.")
                return False
        except Exception as e:
            if t1.HasStarted() and not t1.HasEnded():
                t1.RollBack()
            self.output.print_md(u"❌ **Error**: {}".format(str(e)))
            self.output.print_md(u"```\n{}\n```".format(traceback.format_exc()))
            return False
        finally:
            t1.Dispose()
        return True

    def _create_compression_slab(self, loops, level, elev_base):
        """Create the compression slab and join it to the main slab."""
        self.output.print_md(u"Creating compression slab ({} mm)...".format(self.topping_thickness))
        t2 = nosa_tx.guard(DB.Transaction(self.doc, u"NOSA — Compression slab"))
        t2.Start()
        try:
            self.topping_slab = self.create_topping_slab(loops, level, elev_base)
            if self.topping_slab and self.main_slab:
                try:
                    self.doc.Regenerate()
                    DB.JoinGeometryUtils.JoinGeometry(
                        self.doc, self.main_slab, self.topping_slab)
                except Exception as e:
                    # Cosmetic only — both floors still exist and work
                    # independently even if the seam between them stays
                    # visible.
                    self.output.print_md(
                        u"⚠ Could not join main slab and compression slab "
                        u"(both created, seam may remain visible): {}".format(str(e)))
            if t2.Commit() != DB.TransactionStatus.Committed:
                self.topping_slab = None
        except Exception as e:
            if t2.HasStarted() and not t2.HasEnded():
                t2.RollBack()
            self.output.print_md(u"⚠ Compression slab failed (main waffle slab kept): {}".format(str(e)))
        else:
            if not self.topping_slab:
                self.output.print_md(u"⚠ Warning: Compression slab was not created")
        finally:
            t2.Dispose()

    def _check_openings(self, loops):
        """Report and return False if an opening leaves the boundary or meets another opening."""
        error = _openings_error(loops)
        if error:
            self.output.print_md(u"❌ **Error**: {}".format(error))
            return False
        return True

    def generate_waffle_slab(self, boundary_curves, level=None):
        group = DB.TransactionGroup(self.doc, u"NOSA — Waffle slab")
        try:
            if group.Start() != DB.TransactionStatus.Started:
                raise Exception("Revit could not start the transaction group")
        except Exception as e:
            self.output.print_md(u"❌ **Error**: {}".format(str(e)))
            group.Dispose()
            return False
        ok = False
        try:
            ok = self._generate_waffle_slab(boundary_curves, level)
        finally:
            try:
                if group.HasStarted() and not group.HasEnded():
                    if ok:
                        ok = group.Assimilate() == DB.TransactionStatus.Committed
                    else:
                        group.RollBack()
            except Exception:
                log_swallowed(_LOG, u'generate_waffle_slab.group_end')
                ok = False
            finally:
                group.Dispose()
        return ok

    def _generate_waffle_slab(self, boundary_curves, level=None):
        try:
            loops = build_boundary_loops(boundary_curves)
            if loops is None:
                self.output.print_md(
                    u"❌ **Error**: The selected lines do not form closed loops "
                    u"(check for gaps or overlaps).")
                return False
            if not self._check_openings(loops):
                return False
            self._configure_solid_zones(boundary_curves)
            min_x, max_x, min_y, max_y, elev_base = self._boundary_extents(boundary_curves)
            if loops['holes']:
                self.output.print_md(
                    u"Boundary has {} opening(s); they are kept clear of voids.".format(
                        len(loops['holes'])))
            level = self._resolve_host_level(level, elev_base)
            if level is None:
                return False
            void_positions = self._void_positions(
                loops, min_x, max_x, min_y, max_y, elev_base)
            if not self._create_main_slab(loops, void_positions, level, elev_base):
                return False
            self._create_compression_slab(loops, level, elev_base)
            return True

        except Exception as e:
            self.output.print_md(u"❌ **Error**: {}".format(str(e)))
            self.output.print_md(u"```\n{}\n```".format(traceback.format_exc()))
            return False


def ask_zone_config(num_cols, grid_spacing, output=None):
    """Ask how to build the solid zones around columns: (mode, radius_mm)."""
    from pyrevit import forms

    zone_config = forms.CommandSwitchWindow.show(
        ['Automatic (from column size)', 'Custom global radius', 'Skip solid zones'],
        message='Configure solid zones around {} columns:'.format(num_cols)
    )
    if zone_config is None:
        return None
    if zone_config == 'Custom global radius':
        radius_str = forms.ask_for_string(
            prompt='Enter solid zone radius in mm\n(distance from column center):',
            default=str(int(grid_spacing * 1.5)),
            title='Solid Zone Radius'
        )
        if radius_str is None:
            return None
        try:
            radius = int(radius_str)
            if radius > 0:
                return 'global', radius
        except ValueError:
            log_swallowed(_LOG, u'ask_zone_config.radius')
        forms.alert(u'The radius must be a whole number above 0 mm; using automatic zones.')
    elif zone_config == 'Skip solid zones':
        return 'skip', None
    return 'auto', None


def choose_zone_config(doc, params, boundary):
    """Store the solid-zone choice in params so the preview and the build agree."""
    min_x, max_x, min_y, max_y = boundary_bbox_xy(boundary)
    num_cols = len(_columns_in_extents(doc, min_x, max_x, min_y, max_y))
    choice = ask_zone_config(num_cols, params['intereje']) if num_cols else ('auto', None)
    if choice is None:
        return False
    params['zone_mode'], params['zone_radius_mm'] = choice
    return True


def select_boundary_curves(doc, uidoc):
    from pyrevit import forms

    try:
        refs = uidoc.Selection.PickObjects(
            ObjectType.Element,
            "Select lines defining slab perimeter (ESC to cancel)"
        )

        if not refs:
            return None

        curves = []
        for ref in refs:
            elem = doc.GetElement(ref)

            if hasattr(elem, 'GeometryCurve'):
                curve = elem.GeometryCurve
                if curve:
                    curves.append(curve)
            elif hasattr(elem, 'Location'):
                if isinstance(elem.Location, DB.LocationCurve):
                    curves.append(elem.Location.Curve)

        return curves if curves else None

    except OperationCanceledException:
        return None
    except Exception as e:
        forms.alert("Selection error: {}".format(str(e)))
        return None


def create_rectangular_boundary(uidoc):
    from pyrevit import forms

    try:
        forms.alert(
            "Define rectangular area:\n\n"
            "1. Click first corner\n"
            "2. Click opposite corner",
            title="Rectangular Area"
        )

        pt_a = uidoc.Selection.PickPoint("Click first corner")
        pt_b = uidoc.Selection.PickPoint("Click opposite corner")

        p1 = DB.XYZ(pt_a.X, pt_a.Y, pt_a.Z)
        p2 = DB.XYZ(pt_b.X, pt_a.Y, pt_a.Z)
        p3 = DB.XYZ(pt_b.X, pt_b.Y, pt_b.Z)
        p4 = DB.XYZ(pt_a.X, pt_b.Y, pt_a.Z)

        curves = [
            DB.Line.CreateBound(p1, p2),
            DB.Line.CreateBound(p2, p3),
            DB.Line.CreateBound(p3, p4),
            DB.Line.CreateBound(p4, p1)
        ]

        return curves

    except OperationCanceledException:
        return None
    except Exception as e:
        forms.alert("Selection error: {}".format(str(e)))
        return None


def _preview_error(text):
    return {'outer': [], 'holes': [], 'voids': [], 'void_size': 0.0, 'zones': [],
            'bbox': None, 'area': 0.0, 'error': text}


def build_preview(doc, params, boundary):
    """Real slab outline, openings, voids and automatic solid zones in metres for the preview."""
    loops = build_boundary_loops(boundary)
    if loops is None:
        return _preview_error(u"The selected lines do not form closed loops "
                              u"(check for gaps or overlaps).")
    error = _openings_error(loops)
    if error:
        return _preview_error(error)

    min_x, max_x, min_y, max_y = boundary_bbox_xy(boundary)

    zones_ft = []
    try:
        radius_factor = params.get('radio_macizado_factor', 1.5)
        zone_mode = params.get('zone_mode', 'auto')
        zone_radius_mm = params.get('zone_radius_mm')
        for col in ([] if zone_mode == 'skip' else _columns_in_extents(doc, min_x, max_x, min_y, max_y)):
            pt = col.Location.Point
            if zone_mode == 'global' and zone_radius_mm:
                radius = zone_radius_mm * MM_TO_FEET
            else:
                radius = _auto_zone_radius_ft(col, radius_factor)
            zones_ft.append((pt.X, pt.Y, radius))
    except Exception:
        log_swallowed(_LOG, u'build_preview.columns')

    _void_dim, void_dim_ft, centres = _plan_void_centres_ft(
        loops, min_x, max_x, min_y, max_y,
        params['intereje'], params['ancho_nervio'], zones_ft)

    f = _uc10.FT_TO_M
    outer = [(x * f, y * f) for x, y in loops['outer_poly']]
    holes = [[(x * f, y * f) for x, y in h] for h in loops['hole_polys']]
    area = abs(_geom.polygon_area(outer)) - sum(abs(_geom.polygon_area(h)) for h in holes)
    return {
        'outer': outer,
        'holes': holes,
        'voids': [(x * f, y * f) for x, y in centres],
        'void_size': void_dim_ft * f,
        'zones': [(cx * f, cy * f, r * f) for cx, cy, r in zones_ft],
        'bbox': (min_x * f, min_y * f, max_x * f, max_y * f),
        'area': area,
        'error': None,
    }


def show_preview(doc, params, boundary, PreviewWindowClass):
    preview = PreviewWindowClass(params, build_preview(doc, params, boundary))

    if not preview.ShowDialog():
        return False
    return True
