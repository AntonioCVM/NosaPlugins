# -*- coding: utf-8 -*-
"""nosa_utils.xlsx_reader and the styled writer: round trips, a hand-made workbook, no openpyxl left."""
import datetime
import io
import os
import re
import sys
import tempfile
import unittest
import zipfile

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
_LIB = os.path.join(_ROOT, 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils.xlsx_reader import Workbook, XlsxError, read_rows, sheet_names  # noqa: E402
from nosa_utils.xlsx_writer import StyledCell, style, write_styled_xlsx, write_xlsx  # noqa: E402


def _tmp(name):
    return os.path.join(tempfile.mkdtemp(), name)


def _handmade(path, sheet_xml, styles_xml=None, strings=None):
    z = zipfile.ZipFile(path, 'w')
    z.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
    z.writestr('xl/workbook.xml',
               '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
               '<sheet name="Data" sheetId="1" r:id="rId1"/><sheet name="Other" sheetId="2" r:id="rId2"/>'
               '</sheets></workbook>')
    z.writestr('xl/_rels/workbook.xml.rels',
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="x" Target="worksheets/sheet1.xml"/>'
               '<Relationship Id="rId2" Type="x" Target="/xl/worksheets/sheet2.xml"/></Relationships>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    z.writestr('xl/worksheets/sheet1.xml', '<worksheet %s><sheetData>%s</sheetData></worksheet>' % (ns, sheet_xml))
    z.writestr('xl/worksheets/sheet2.xml',
               '<worksheet %s><sheetData><row r="1"><c r="A1"><v>7</v></c></row></sheetData></worksheet>' % ns)
    if strings is not None:
        z.writestr('xl/sharedStrings.xml', '<sst %s>%s</sst>' % (ns, strings))
    if styles_xml:
        z.writestr('xl/styles.xml', '<styleSheet %s>%s</styleSheet>' % (ns, styles_xml))
    z.close()
    return path


class XlsxReaderTests(unittest.TestCase):

    def test_round_trip_with_non_ascii_text(self):
        path = _tmp('rt.xlsx')
        write_xlsx(path, u'Piles', [[u'Mark', u'Ø (mm)', u'Incl. (°)'], [u'Cañón', 600, 1.5], [u'', None, u'x']])
        self.assertEqual(sheet_names(path), [u'Piles'])
        self.assertEqual(read_rows(path), [[u'Mark', u'Ø (mm)', u'Incl. (°)'], [u'Cañón', 600, 1.5],
                                          [None, None, u'x']])

    def test_styled_writer_reads_back_and_keeps_text_marks(self):
        path = _tmp('styled.xlsx')
        head = style(bold=True, color='FFFFFF', fill='FF5F00', border=True, halign='center')
        table = [[StyledCell(u'TITLE — Ñ', head)], [], [StyledCell(u'01', head), 3, u'<&>']]
        write_styled_xlsx(path, u'S', table, widths=[10, 5], merges=[u'A1:C1'], freeze=u'A4')
        rows = read_rows(path)
        self.assertEqual(rows[0][0], u'TITLE — Ñ')
        self.assertEqual(rows[2], [u'01', 3, u'<&>'])        # a mark such as 01 is not turned into a number
        z = zipfile.ZipFile(path)
        sheet = z.read('xl/worksheets/sheet1.xml').decode('utf-8')
        styles = z.read('xl/styles.xml').decode('utf-8')
        z.close()
        self.assertIn('<mergeCell ref="A1:C1"/>', sheet)
        self.assertIn('ySplit="3"', sheet)
        self.assertIn('rgb="FFFF5F00"', styles)

    def test_handmade_workbook_shared_inline_bool_sparse_and_dates(self):
        sheet = ('<row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="inlineStr"><is><t>inline</t></is></c></row>'
                 '<row r="3"><c r="B3" t="b"><v>1</v></c><c r="C3" s="1"><v>45000</v></c>'
                 '<c r="D3"><v>2.5</v></c><c r="E3" t="str"><v>formula text</v></c></row>')
        styles = ('<numFmts count="1"><numFmt numFmtId="164" formatCode="dd/mm/yyyy"/></numFmts>'
                  '<cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="164"/></cellXfs>')
        strings = '<si><t>Rich</t></si><si><r><t>A</t></r><r><t>B</t></r></si>'
        path = _handmade(_tmp('hand.xlsx'), sheet, styles, strings)
        with Workbook(path) as book:
            self.assertEqual(book.sheet_names, [u'Data', u'Other'])
            rows = book.rows()
            self.assertEqual(book.rows(u'Other'), [[7]])
        self.assertEqual(rows[0], [u'Rich', None, u'inline', None, None])
        self.assertEqual(rows[1], [None] * 5)
        self.assertEqual(rows[2][1], True)
        self.assertEqual(rows[2][2], datetime.datetime(2023, 3, 15))
        self.assertEqual(rows[2][3:], [2.5, u'formula text'])

    def test_errors_are_explicit(self):
        bad = _tmp('bad.xlsx')
        with io.open(bad, 'w') as stream:
            stream.write(u'not a zip')
        self.assertRaises(XlsxError, read_rows, bad)
        good = _tmp('ok.xlsx')
        write_xlsx(good, u'One', [[1]])
        self.assertRaises(XlsxError, read_rows, good, u'Missing')

    def test_no_source_file_imports_openpyxl(self):
        offenders = []
        for top in ('NOSA.tab', 'lib', 'hooks'):
            for base, dirs, names in os.walk(os.path.join(_ROOT, top)):
                dirs[:] = [d for d in dirs if d not in ('tests', '__pycache__')]
                for name in names:
                    if name.endswith('.py'):
                        with io.open(os.path.join(base, name), encoding='utf-8-sig') as stream:
                            if re.search(r'^\s*(import|from)\s+openpyxl', stream.read(), re.M):
                                offenders.append(os.path.join(base, name))
        self.assertEqual(offenders, [])


if __name__ == '__main__':
    unittest.main()
