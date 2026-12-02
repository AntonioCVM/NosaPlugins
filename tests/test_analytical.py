# -*- coding: utf-8 -*-
"""nosa_utils.analytical: association, supports, releases, member forces and manual loads (C3)."""
import os
import shutil
import sys
import tempfile
import types
import unittest

_LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils import analytical  # noqa: E402
from nosa_utils.xlsx_writer import write_xlsx  # noqa: E402


class Pt(object):
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = x, y, z

    def DistanceTo(self, other):
        return ((self.X - other.X) ** 2 + (self.Y - other.Y) ** 2 + (self.Z - other.Z) ** 2) ** 0.5


class Id(object):
    def __init__(self, value):
        self.IntegerValue = self.Value = value


class Curve(object):
    def __init__(self, a, b):
        self.a, self.b = a, b

    def GetEndPoint(self, i):
        return self.a if i == 0 else self.b


class Member(object):
    def __init__(self, ident, a, b, release='Fixed', states=None, forces=()):
        self.Id = Id(ident)
        self._curve = Curve(a, b)
        self._release, self._states, self._forces = release, states, forces

    def GetCurve(self):
        return self._curve

    def GetReleaseType(self, end):
        if self._release is None:
            raise AttributeError('GetReleaseType')
        return self._release

    def GetReleaseConditions(self, end):
        return types.SimpleNamespace(**dict(zip(('Fx', 'Fy', 'Fz', 'Mx', 'My', 'Mz'), self._states)))

    def GetMemberForces(self):
        return list(self._forces)


class Manager(object):
    def __init__(self, table, doc):
        self.table = table

    def HasAssociation(self, eid):
        return eid.Value in self.table

    def GetAssociatedElementIds(self, eid):
        return [Id(v) for v in self.table[eid.Value]]


class Doc(object):
    def __init__(self, members):
        self.members = dict((m.Id.Value, m) for m in members)

    def GetElement(self, eid):
        return self.members.get(eid.Value)


def _fake_db(table):
    db = types.ModuleType('Autodesk.Revit.DB')
    structure = types.SimpleNamespace(
        AnalyticalToPhysicalAssociationManager=types.SimpleNamespace(
            GetAnalyticalToPhysicalAssociationManager=lambda doc: Manager(table, doc)))
    db.Structure = structure
    # 1 ft = 0.3048 m; 1 kN is 1000 N: internal unit of force is lbf-ish, use a clean fake factor of 2
    db.UnitTypeId = types.SimpleNamespace(Kilonewtons='kN', KilonewtonMeters='kNm')
    db.UnitUtils = types.SimpleNamespace(ConvertFromInternalUnits=lambda value, unit: value * 2.0)
    return db


class AnalyticalTests(unittest.TestCase):

    def setUp(self):
        self._saved = dict((n, sys.modules.get(n)) for n in ('Autodesk', 'Autodesk.Revit', 'Autodesk.Revit.DB'))
        self.install({})

    def install(self, table):
        db = _fake_db(table)
        revit = types.ModuleType('Autodesk.Revit')
        revit.DB = db
        auto = types.ModuleType('Autodesk')
        auto.Revit = revit
        sys.modules.update({'Autodesk': auto, 'Autodesk.Revit': revit, 'Autodesk.Revit.DB': db})

    def tearDown(self):
        for name, mod in self._saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod

    def test_association_present_and_absent(self):
        column = types.SimpleNamespace(Id=Id(10))
        orphan = types.SimpleNamespace(Id=Id(11))
        member = Member(100, Pt(0, 0, 0), Pt(0, 0, 3))
        self.install({10: [100]})
        doc = Doc([member])
        self.assertIs(analytical.analytical_for(doc, column), member)
        self.assertIsNone(analytical.analytical_for(doc, orphan))
        self.assertIsNone(analytical.analytical_for(doc, None))

    def test_has_support_by_host_and_by_point(self):
        member = Member(100, Pt(0, 0, 0), Pt(0, 0, 3))
        physical = types.SimpleNamespace(Id=Id(10))
        self.assertFalse(analytical.has_support(member, physical, []))
        self.assertTrue(analytical.has_support(member, physical, [(10, None)]))
        self.assertTrue(analytical.has_support(member, physical, [(None, Pt(0.1, 0, 0))]))
        self.assertFalse(analytical.has_support(member, physical, [(None, Pt(5, 5, 5))]))
        self.assertFalse(analytical.has_support(None, physical, [(10, None)]))

    def test_release_reading(self):
        fixed = Member(1, Pt(0, 0, 0), Pt(0, 0, 1), 'Fixed')
        self.assertEqual(analytical.end_release(fixed, 'start')['type'], 'Fixed')
        free = Member(2, Pt(0, 0, 0), Pt(0, 0, 1), 'UserDefined', ['Released'] * 6)
        self.assertTrue(analytical.is_fully_released(analytical.end_release(free, 'end')))
        partial = Member(3, Pt(0, 0, 0), Pt(0, 0, 1), 'UserDefined', ['Fixed'] * 3 + ['Released'] * 3)
        self.assertFalse(analytical.is_fully_released(analytical.end_release(partial, 'end')))
        self.assertIsNone(analytical.end_release(Member(4, Pt(0, 0, 0), Pt(0, 0, 1), None), 'end'))
        self.assertFalse(analytical.is_fully_released(None))

    def test_forces_are_converted_and_base_is_the_lower_end(self):
        force = types.SimpleNamespace(X=-50.0, Y=1.0, Z=2.0)
        moment = types.SimpleNamespace(X=3.0, Y=4.0, Z=0.0)
        entries = [types.SimpleNamespace(Start=True, Force=force, Moment=moment),
                   types.SimpleNamespace(Start=False, Force=types.SimpleNamespace(X=9.0, Y=0.0, Z=0.0), Moment=moment)]
        member = Member(1, Pt(0, 0, 3), Pt(0, 0, 0), forces=entries)     # curve runs downwards: end is the base
        base = analytical.base_forces(member)
        self.assertEqual(base['N'], 18.0)
        self.assertFalse(base['at_start'])
        self.assertEqual(analytical.member_forces(Member(2, Pt(0, 0, 0), Pt(0, 0, 1)))[:0], [])
        self.assertIsNone(analytical.base_forces(Member(2, Pt(0, 0, 0), Pt(0, 0, 1))))

    def test_forces_on_foundation_sums_axial_and_keeps_single_moment(self):
        moment = types.SimpleNamespace(X=1.0, Y=2.0, Z=0.0)

        def column(ident, x, n):
            force = types.SimpleNamespace(X=n, Y=0.0, Z=0.0)
            return (None, Member(ident, Pt(x, 0, 0), Pt(x, 0, 3),
                                 forces=[types.SimpleNamespace(Start=True, Force=force, Moment=moment)]))

        box = types.SimpleNamespace(Min=Pt(-1, -1, -1), Max=Pt(1, 1, 1))
        foundation = types.SimpleNamespace(get_BoundingBox=lambda view: box)
        one = analytical.forces_on_foundation(foundation, [column(1, 0, 10.0), column(2, 50, 99.0)])
        self.assertEqual(one['N'], 20.0)
        self.assertEqual(one['Mx'], 2.0)
        two = analytical.forces_on_foundation(foundation, [column(1, 0, 10.0), column(2, 0.5, 5.0)])
        self.assertEqual(two['N'], 30.0)
        self.assertIsNone(two['Mx'])
        self.assertIsNone(analytical.forces_on_foundation(foundation, [column(1, 50, 1.0)]))


class ManualLoadsTests(unittest.TestCase):

    def setUp(self):
        self.folder = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_missing_file_is_an_empty_table(self):
        table = analytical.load_manual_loads(os.path.join(self.folder, 'none.xlsx'))
        self.assertEqual(table, {'mark': {}, 'id': {}})
        self.assertIsNone(analytical.manual_loads_for(table, 1, u'PC1'))

    def test_reads_loads_by_mark_and_id_with_accents(self):
        path = os.path.join(self.folder, u'cargas_ñ.xlsx')
        write_xlsx(path, u'Loads', [[u'Mark', u'Id', u'N (kN)', u'Vx', u'Vy', u'Mx', u'My'],
                                    [u'PC1', 1234, 850.5, 10, 20, 5, 6],
                                    [u'Zapata ñ', None, 400, None, None, None, None],
                                    [u'', None, None, None, None, None, None]])
        table = analytical.load_manual_loads(path)
        self.assertEqual(table['mark'][u'PC1']['N'], 850.5)
        self.assertEqual(table['id'][1234]['My'], 6.0)
        self.assertEqual(table['mark'][u'Zapata ñ']['N'], 400.0)
        self.assertIsNone(table['mark'][u'Zapata ñ']['Vx'])
        self.assertEqual(analytical.manual_loads_for(table, 1234, u'other')['N'], 850.5)
        self.assertEqual(analytical.manual_loads_for(table, 9, u'PC1')['N'], 850.5)
        self.assertIsNone(analytical.manual_loads_for(table, 9, u'PC9'))

    def test_import_copies_a_valid_sheet_to_the_destination(self):
        source = os.path.join(self.folder, u'cargas_ñ.xlsx')
        write_xlsx(source, u'Loads', [[u'Mark', u'N', u'Vx', u'Vy', u'Mx', u'My'],
                                      [u'PC1', 850, 1, 2, 3, 4], [u'PC2', 700, 1, 2, 3, 4]])
        destination = os.path.join(self.folder, 'NOSA_Configs', 'foundation_loads.xlsx')
        self.assertEqual(analytical.import_manual_loads(source, destination), 2)
        self.assertEqual(analytical.load_manual_loads(destination)['mark'][u'PC2']['N'], 700.0)

    def test_import_rejects_a_sheet_without_loads_and_keeps_the_old_file(self):
        destination = os.path.join(self.folder, 'foundation_loads.xlsx')
        write_xlsx(destination, u'Loads', [[u'Mark', u'N'], [u'PC1', 100]])
        bad = os.path.join(self.folder, 'bad.xlsx')
        write_xlsx(bad, u'Loads', [[u'Name', u'Weight'], [u'PC1', 100]])
        with self.assertRaises(ValueError):
            analytical.import_manual_loads(bad, destination)
        self.assertEqual(analytical.load_manual_loads(destination)['mark'][u'PC1']['N'], 100.0)


if __name__ == '__main__':
    unittest.main()
