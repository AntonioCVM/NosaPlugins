# -*- coding: utf-8 -*-
"""Structural analytical model (Revit 2024-2027): physical element -> analytical member, supports, releases, forces."""
import os

from nosa_utils.revit_helpers import get_id_value
from nosa_utils.telemetry import log_swallowed

_LOG = u'nosa_utils.analytical'
_SUPPORT_TOL_FT = 0.5       # a support point this close to a member end supports that end (~150 mm)
_REACTION_KEYS = ('N', 'Vx', 'Vy', 'Mx', 'My')

try:
    _TEXT = unicode
except NameError:
    _TEXT = str  # CPython 3 compat


def _db():
    from Autodesk.Revit import DB
    return DB


# -- association physical <-> analytical ------------------------------------------------------

def association_manager(doc):
    """The document's AnalyticalToPhysicalAssociationManager, or None (logged) when it is not available."""
    try:
        DB = _db()
        return DB.Structure.AnalyticalToPhysicalAssociationManager.GetAnalyticalToPhysicalAssociationManager(doc)
    except Exception:
        log_swallowed(_LOG, u'association_manager')
        return None


def analytical_for(doc, element, manager=None):
    """The analytical element associated with a physical element, or None when it has none."""
    manager = manager if manager is not None else association_manager(doc)
    if manager is None or element is None:
        return None
    try:
        if not manager.HasAssociation(element.Id):
            return None
        ids = list(manager.GetAssociatedElementIds(element.Id))
    except Exception:
        log_swallowed(_LOG, u'analytical_for')
        return None
    for eid in ids:
        try:
            found = doc.GetElement(eid)
        except Exception:
            log_swallowed(_LOG, u'analytical_for.GetElement')
            continue
        if found is not None:
            return found
    return None


# -- supports ---------------------------------------------------------------------------------

def support_index(doc):
    """[(host element id or None, point or None)] of every boundary condition (support) in the model."""
    supports = []
    try:
        DB = _db()
        found = DB.FilteredElementCollector(doc).OfClass(DB.Structure.BoundaryConditions).ToElements()
    except Exception:
        log_swallowed(_LOG, u'support_index')
        return supports
    for bc in found:
        host = point = None
        try:
            host = get_id_value(bc.HostElementId)
        except Exception:
            log_swallowed(_LOG, u'support_index.HostElementId')
        try:
            point = bc.Point
        except Exception:
            log_swallowed(_LOG, u'support_index.Point')   # line/area supports have no single point
        supports.append((host, point))
    return supports


def _curve_ends(member):
    try:
        curve = member.GetCurve()
        return curve.GetEndPoint(0), curve.GetEndPoint(1)
    except Exception:
        log_swallowed(_LOG, u'_curve_ends')
        return None, None


def _near(a, b, tol):
    return a is not None and b is not None and a.DistanceTo(b) <= tol


def has_support(member, physical, supports, tol_ft=_SUPPORT_TOL_FT):
    """True when a boundary condition is hosted by the element or sits at either end of its analytical curve."""
    if member is None:
        return False
    ids = set()
    for source in (physical, member):
        try:
            ids.add(get_id_value(source.Id))
        except Exception:
            log_swallowed(_LOG, u'has_support.Id')
    start, end = _curve_ends(member)
    for host, point in supports:
        if host is not None and host in ids:
            return True
        if _near(point, start, tol_ft) or _near(point, end, tol_ft):
            return True
    return False


# -- releases ---------------------------------------------------------------------------------

def end_release(member, end):
    """{'type': 'Fixed'|'Pinned'|'BendingMoment'|'UserDefined', 'states': [Fx..Mz names] or None}; None if unreadable."""
    try:
        rtype = str(member.GetReleaseType(end))
    except Exception:
        log_swallowed(_LOG, u'end_release.GetReleaseType')
        return None
    states = None
    if rtype == u'UserDefined':
        try:
            cond = member.GetReleaseConditions(end)
            states = [str(getattr(cond, name)) for name in ('Fx', 'Fy', 'Fz', 'Mx', 'My', 'Mz')]
        except Exception:
            log_swallowed(_LOG, u'end_release.GetReleaseConditions')
    return {'type': rtype, 'states': states}


def is_fully_released(release):
    """True only when all six degrees of freedom are released (the end is disconnected)."""
    return bool(release) and release['type'] == u'UserDefined' and bool(release['states']) and \
        all(state == u'Released' for state in release['states'])


# -- member forces (only present when an analysis tool wrote them into the model) -------------

def _kn(value):
    DB = _db()
    return DB.UnitUtils.ConvertFromInternalUnits(value, DB.UnitTypeId.Kilonewtons)


def _knm(value):
    DB = _db()
    return DB.UnitUtils.ConvertFromInternalUnits(value, DB.UnitTypeId.KilonewtonMeters)


def _is_start(flag):
    return bool(flag) if isinstance(flag, bool) else float(flag) <= 0.5


def member_forces(member):
    """[{'at_start': bool, 'N','Vx','Vy' (kN), 'Mx','My' (kN.m)}]; [] when the model holds no forces.

    N is the force along the member axis (local X) and Vx/Vy are local Y/Z; Mx/My are the local moments.
    """
    try:
        raw = member.GetMemberForces()
        entries = list(raw) if raw is not None else []
    except Exception:
        log_swallowed(_LOG, u'member_forces')
        return []
    result = []
    for item in entries:
        try:
            result.append({
                'at_start': _is_start(item.Start),
                'N': _kn(item.Force.X), 'Vx': _kn(item.Force.Y), 'Vy': _kn(item.Force.Z),
                'Mx': _knm(item.Moment.X), 'My': _knm(item.Moment.Y),
            })
        except Exception:
            log_swallowed(_LOG, u'member_forces.item')
    return result


def base_forces(member):
    """Forces at the lower end of a member (a column base), or None when there are none."""
    start, end = _curve_ends(member)
    if start is None:
        return None
    at_start = start.Z <= end.Z
    for entry in member_forces(member):
        if entry['at_start'] == at_start:
            return entry
    return None


def base_point(member):
    start, end = _curve_ends(member)
    if start is None:
        return None
    return start if start.Z <= end.Z else end


def column_members(doc):
    """[(physical column, analytical member)] for every structural column that has an analytical member."""
    DB = _db()
    manager = association_manager(doc)
    pairs = []
    for column in (DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_StructuralColumns)
                   .WhereElementIsNotElementType().ToElements()):
        member = analytical_for(doc, column, manager)
        if member is not None:
            pairs.append((column, member))
    return pairs


def forces_on_foundation(foundation, columns, tol_ft=_SUPPORT_TOL_FT):
    """Envelope of the base forces of the columns that land on the foundation, or None when there are none.

    Moments are reported only when a single column lands on it (moments of several columns need a common point).
    """
    try:
        box = foundation.get_BoundingBox(None)
    except Exception:
        log_swallowed(_LOG, u'forces_on_foundation.bbox')
        return None
    if box is None:
        return None
    landed = []
    for _, member in columns:
        point = base_point(member)
        if point is None:
            continue
        if box.Min.X - tol_ft <= point.X <= box.Max.X + tol_ft and box.Min.Y - tol_ft <= point.Y <= box.Max.Y + tol_ft \
                and box.Min.Z - tol_ft <= point.Z <= box.Max.Z + tol_ft:
            forces = base_forces(member)
            if forces is not None:
                landed.append(forces)
    if not landed:
        return None
    result = dict((key, sum(f[key] for f in landed)) for key in ('N', 'Vx', 'Vy'))
    single = len(landed) == 1
    result['Mx'] = landed[0]['Mx'] if single else None
    result['My'] = landed[0]['My'] if single else None
    result['members'] = len(landed)
    return result


# -- loads typed in by hand or imported from a calculation sheet ------------------------------

_COLUMN_ALIASES = {
    'mark': ('mark', 'marca', 'element', 'name'),
    'id': ('id', 'element id', 'elementid'),
    'N': ('n', 'n (kn)', 'n_kn', 'n kn', 'axial', 'axial (kn)'),
    'Vx': ('vx', 'vx (kn)', 'vx_kn'),
    'Vy': ('vy', 'vy (kn)', 'vy_kn'),
    'Mx': ('mx', 'mx (kn.m)', 'mx (knm)', 'mx_knm', 'mx (kn·m)'),
    'My': ('my', 'my (kn.m)', 'my (knm)', 'my_knm', 'my (kn·m)'),
}


def default_loads_path():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    return os.path.join(root, 'NOSA_Configs', 'foundation_loads.xlsx')


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def load_manual_loads(path=None):
    """{'mark': {...}, 'id': {...}} from a sheet with columns Mark and/or Id, N, Vx, Vy, Mx, My (kN, kN.m)."""
    from nosa_utils.xlsx_reader import read_rows
    path = path or default_loads_path()
    table = {'mark': {}, 'id': {}}
    if not os.path.isfile(path):
        return table
    rows = read_rows(path)
    if not rows:
        return table
    header = [_TEXT(cell).strip().lower() if cell is not None else u'' for cell in rows[0]]
    column = {}
    for key, aliases in _COLUMN_ALIASES.items():
        for index, name in enumerate(header):
            if name in aliases:
                column[key] = index
                break
    for row in rows[1:]:
        loads = {}
        for key in _REACTION_KEYS:
            index = column.get(key)
            loads[key] = _number(row[index]) if index is not None and index < len(row) else None
        if all(v is None for v in loads.values()):
            continue
        if 'mark' in column and column['mark'] < len(row) and row[column['mark']] not in (None, u''):
            table['mark'][_TEXT(row[column['mark']]).strip()] = loads
        if 'id' in column and column['id'] < len(row):
            ident = _number(row[column['id']])
            if ident is not None:
                table['id'][int(ident)] = loads
    return table


def manual_loads_for(table, element_id, mark):
    """The typed-in loads of an element (by id first, then by mark), or None."""
    if table is None:
        return None
    return table['id'].get(element_id) or (table['mark'].get(mark) if mark else None)


NO_FORCES_MESSAGE = u'No forces in model: write member forces from an analysis program or fill NOSA_Configs\\foundation_loads.xlsx'


def _mark_of(element):
    try:
        param = element.get_Parameter(_db().BuiltInParameter.ALL_MODEL_MARK)
        if param is not None and param.HasValue:
            return param.AsString() or u''
    except Exception:
        log_swallowed(_LOG, u'_mark_of')
    return u''


def foundation_loads(element, columns, manual_table):
    """Loads of a foundation: member forces of the columns on it, else the loads sheet, else None.

    Returns {'N','Vx','Vy','Mx','My' (kN, kN.m; moments may be None), 'source': 'model'|'file'}.
    """
    forces = forces_on_foundation(element, columns)
    if forces is not None:
        result = dict((key, forces[key]) for key in _REACTION_KEYS)
        result['source'] = u'model'
        result['members'] = forces['members']
        return result
    try:
        element_id = get_id_value(element.Id)
    except Exception:
        log_swallowed(_LOG, u'foundation_loads.Id')
        element_id = None
    typed = manual_loads_for(manual_table, element_id, _mark_of(element))
    if typed is not None and typed.get('N') is not None:
        result = dict(typed)
        result['source'] = u'file'
        return result
    return None


def import_manual_loads(source, destination=None):
    """Validate a loads sheet and copy it to the default location; returns the number of marks and ids read.

    Raises ValueError when the sheet has no usable row (the destination is then left untouched).
    """
    import shutil
    table = load_manual_loads(source)
    count = len(table['mark']) + len(table['id'])
    if count == 0:
        raise ValueError(u'No loads found: the first row must name the columns Mark or Id, N, Vx, Vy, Mx, My.')
    destination = destination or default_loads_path()
    folder = os.path.dirname(destination)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    if os.path.abspath(source) != os.path.abspath(destination):
        shutil.copyfile(source, destination)
    return count


def safe_manual_loads(path=None):
    """load_manual_loads that logs and returns an empty table when the sheet cannot be read."""
    try:
        return load_manual_loads(path)
    except Exception:
        log_swallowed(_LOG, u'safe_manual_loads')
        return {'mark': {}, 'id': {}}
