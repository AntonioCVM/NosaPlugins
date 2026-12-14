# -*- coding: utf-8 -*-
"""export_io writes accented text, numbers and None without blanking cells."""
import io
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB = os.path.join(ROOT, 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from tests_support import revit_stubs  # noqa: E402,F401
from nosa_utils import export_io  # noqa: E402


class CellTests(unittest.TestCase):
    def test_cell_keeps_unicode_numbers_and_none(self):
        self.assertEqual(export_io._cell(u'Cimentación Ø16'), u'Cimentación Ø16')
        self.assertEqual(export_io._cell(12), u'12')
        self.assertEqual(export_io._cell(2.5), u'2.5')
        self.assertEqual(export_io._cell(None), u'')

    def test_write_csv_round_trip_with_accents(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, 'x.csv')
        try:
            export_io.write_csv(path, [u'Nombre', u'Ø (mm)'], [[u'Pilar «P1»', 16], [u'Muro ñ', None]])
            with io.open(path, encoding='utf-8-sig') as f:
                text = f.read()
            self.assertIn(u'Pilar «P1»', text)
            self.assertIn(u'Muro ñ', text)
            self.assertIn(u'16', text)
        finally:
            os.remove(path)
            os.rmdir(d)


if __name__ == '__main__':
    unittest.main()
