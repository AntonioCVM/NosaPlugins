# -*- coding: utf-8 -*-
"""Reads the cell values of an .xlsx/.xlsm workbook with zipfile + ElementTree (no openpyxl)."""
from __future__ import absolute_import, division, print_function, unicode_literals
import datetime
import re
import zipfile
import xml.etree.ElementTree as ET

try:
    unicode
except NameError:
    unicode = str  # CPython 3 compat

_MAIN = u'{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
_REL = u'{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
_EPOCH = datetime.datetime(1899, 12, 30)
_DATE_BUILTIN = frozenset(list(range(14, 23)) + [27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 45, 46, 47, 50,
                                                 51, 52, 53, 54, 55, 56, 57, 58])
_CELL_REF = re.compile(r'^([A-Za-z]+)(\d+)$')


class XlsxError(Exception):
    """The file is not a readable .xlsx workbook."""


def _column_index(letters):
    index = 0
    for ch in letters.upper():
        index = index * 26 + (ord(ch) - 64)
    return index - 1


def _text(node):
    """Concatenated <t> text of a shared/inline string, ignoring phonetic runs."""
    parts = []
    for child in node:
        if child.tag == _MAIN + u't':
            parts.append(child.text or u'')
        elif child.tag == _MAIN + u'r':
            for sub in child:
                if sub.tag == _MAIN + u't':
                    parts.append(sub.text or u'')
    return u''.join(parts)


def _is_date_format(code):
    code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', u'', code or u'').lower()
    return bool(re.search(r'[ymdhs]', code))


def _number(text):
    try:
        if re.match(r'^-?\d+$', text):
            return int(text)
        return float(text)
    except ValueError:
        return text


class Workbook(object):
    """Open workbook: sheet_names and rows(sheet) -> list of lists (str, int, float, bool, datetime, None)."""

    def __init__(self, path):
        try:
            self._zip = zipfile.ZipFile(path)
        except (zipfile.BadZipfile, IOError, OSError) as error:
            raise XlsxError(u'Not a valid .xlsx file: {}'.format(error))
        try:
            self._sheets = self._read_sheet_list()
            self._strings = self._read_shared_strings()
            self._date_xfs = self._read_date_styles()
        except Exception:
            self._zip.close()
            raise

    def close(self):
        self._zip.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @property
    def sheet_names(self):
        return [name for name, _ in self._sheets]

    def _xml(self, part):
        try:
            return ET.fromstring(self._zip.read(part))
        except KeyError:
            raise XlsxError(u'Missing part in workbook: {}'.format(part))
        except ET.ParseError as error:
            raise XlsxError(u'Unreadable part {}: {}'.format(part, error))

    def _read_sheet_list(self):
        book = self._xml('xl/workbook.xml')
        targets = {}
        for rel in self._xml('xl/_rels/workbook.xml.rels'):
            target = rel.get('Target') or u''
            targets[rel.get('Id')] = target.lstrip(u'/') if target.startswith(u'/') else u'xl/' + target
        sheets = []
        container = book.find(_MAIN + u'sheets')
        for sheet in (container if container is not None else []):
            part = targets.get(sheet.get(_REL + u'id'))
            if part:
                sheets.append((sheet.get('name'), part))
        return sheets

    def _read_shared_strings(self):
        try:
            root = self._xml('xl/sharedStrings.xml')
        except XlsxError:
            return []
        return [_text(item) for item in root.findall(_MAIN + u'si')]

    def _read_date_styles(self):
        try:
            root = self._xml('xl/styles.xml')
        except XlsxError:
            return set()
        custom = {}
        formats = root.find(_MAIN + u'numFmts')
        for fmt in (formats if formats is not None else []):
            custom[int(fmt.get('numFmtId'))] = fmt.get('formatCode')
        dates = set()
        xfs = root.find(_MAIN + u'cellXfs')
        for index, xf in enumerate(xfs if xfs is not None else []):
            fid = int(xf.get('numFmtId') or 0)
            if fid in custom:
                if _is_date_format(custom[fid]):
                    dates.add(index)
            elif fid in _DATE_BUILTIN:
                dates.add(index)
        return dates

    def _value(self, cell):
        kind = cell.get('t')
        if kind == u'inlineStr':
            node = cell.find(_MAIN + u'is')
            return _text(node) if node is not None else None
        node = cell.find(_MAIN + u'v')
        raw = node.text if node is not None else None
        if raw is None or raw == u'':
            return None
        if kind == u's':
            index = int(raw)
            return self._strings[index] if index < len(self._strings) else None
        if kind == u'b':
            return raw == u'1'
        if kind in (u'str', u'e'):
            return raw
        value = _number(raw)
        if isinstance(value, (int, float)) and int(cell.get('s') or 0) in self._date_xfs:
            try:
                return _EPOCH + datetime.timedelta(days=value)
            except (OverflowError, ValueError):
                return value
        return value

    def rows(self, sheet=None):
        """All rows from row 1, padded to the widest row; sheet = name, 0-based index or None (first)."""
        if not self._sheets:
            return []
        if sheet is None:
            part = self._sheets[0][1]
        elif isinstance(sheet, int):
            part = self._sheets[sheet][1]
        else:
            matches = [p for n, p in self._sheets if n == sheet]
            if not matches:
                raise XlsxError(u'Sheet not found: {}'.format(sheet))
            part = matches[0]
        data = self._xml(part).find(_MAIN + u'sheetData')
        table, width = {}, 0
        for row in (data if data is not None else []):
            number = int(row.get('r') or (max(table) + 1 if table else 1))
            cells, next_col = {}, 0
            for cell in row:
                match = _CELL_REF.match(cell.get('r') or u'')
                col = _column_index(match.group(1)) if match else next_col
                next_col = col + 1
                value = self._value(cell)
                if value is not None:
                    cells[col] = value
            if cells:
                table[number] = cells
                width = max(width, max(cells) + 1)
        last = max(table) if table else 0
        return [[table.get(r, {}).get(c) for c in range(width)] for r in range(1, last + 1)]


def sheet_names(path):
    with Workbook(path) as book:
        return book.sheet_names


def read_rows(path, sheet=None):
    with Workbook(path) as book:
        return book.rows(sheet)
