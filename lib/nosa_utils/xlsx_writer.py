# -*- coding: utf-8 -*-
"""
Minimal .xlsx writer (one sheet, text and numbers, bold wrapped header, thin borders, column
widths, row heights and PNG pictures anchored to cells). Pure Python + zipfile: pyRevit's
IronPython has no openpyxl (T7.5, 2026-10-03).
"""
from __future__ import absolute_import, division, print_function, unicode_literals
import collections
import re
import zipfile

try:
    unicode
except NameError:
    unicode = str  # CPython 3 compat

EMU_PER_MM = 36000

_CONTENT_TYPES = u'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Default Extension="png" ContentType="image/png"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
{drawing}</Types>'''

_ROOT_RELS = u'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>'''

_WORKBOOK = u'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="{name}" sheetId="1" r:id="rId1"/></sheets>
</workbook>'''

_WORKBOOK_RELS = u'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>'''

# style 0: plain; 1: header (bold, wrapped, centred, bordered); 2: body (centred, bordered)
_STYLES = u'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="2"><font><sz val="10"/><name val="Arial"/></font><font><b/><sz val="10"/><name val="Arial"/></font></fonts>
<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>
<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>
<border><left style="thin"/><right style="thin"/><top style="thin"/><bottom style="thin"/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="3">
<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
<xf numFmtId="0" fontId="1" fillId="0" borderId="1" xfId="0" applyFont="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf>
</cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''


def _esc(text):
    return (unicode(text).replace(u'&', u'&amp;').replace(u'<', u'&lt;').replace(u'>', u'&gt;')
            .replace(u'"', u'&quot;'))


def column_letter(index):
    """0 -> A, 25 -> Z, 26 -> AA."""
    letters = u''
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = u'ABCDEFGHIJKLMNOPQRSTUVWXYZ'[rem] + letters
    return letters


def _cell(ref, value, style):
    if isinstance(value, bool) or value is None or value == u'':
        return u'<c r="{}" s="{}"/>'.format(ref, style)
    if isinstance(value, (int, float)):
        return u'<c r="{}" s="{}"><v>{}</v></c>'.format(ref, style, repr(value) if isinstance(value, float) else value)
    return u'<c r="{}" s="{}" t="inlineStr"><is><t xml:space="preserve">{}</t></is></c>'.format(
        ref, style, _esc(value))


def _sheet_xml(rows, widths, heights, header_rows, has_drawing):
    parts = [u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             u'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
             u'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">']
    if widths:
        parts.append(u'<cols>')
        for i, width in enumerate(widths):
            parts.append(u'<col min="{0}" max="{0}" width="{1}" customWidth="1"/>'.format(i + 1, width))
        parts.append(u'</cols>')
    parts.append(u'<sheetData>')
    for r, row in enumerate(rows):
        attrs = u' ht="{}" customHeight="1"'.format(heights[r]) if r in heights else u''
        parts.append(u'<row r="{}"{}>'.format(r + 1, attrs))
        style = 1 if r in header_rows else 2
        for c, value in enumerate(row):
            parts.append(_cell(u'{}{}'.format(column_letter(c), r + 1), value, style))
        parts.append(u'</row>')
    parts.append(u'</sheetData>')
    if has_drawing:
        parts.append(u'<drawing r:id="rId1"/>')
    parts.append(u'</worksheet>')
    return u''.join(parts)


def _drawing_xml(images):
    parts = [u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             u'<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing" '
             u'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
             u'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">']
    for n, image in enumerate(images, start=1):
        parts.append(
            u'<xdr:oneCellAnchor><xdr:from><xdr:col>{col}</xdr:col><xdr:colOff>{dx}</xdr:colOff>'
            u'<xdr:row>{row}</xdr:row><xdr:rowOff>{dy}</xdr:rowOff></xdr:from>'
            u'<xdr:ext cx="{cx}" cy="{cy}"/>'
            u'<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="{n}" name="Picture {n}"/><xdr:cNvPicPr/></xdr:nvPicPr>'
            u'<xdr:blipFill><a:blip r:embed="rId{n}"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill>'
            u'<xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            u'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic><xdr:clientData/>'
            u'</xdr:oneCellAnchor>'.format(
                n=n, col=image['col'], row=image['row'], dx=int(image.get('offset_mm', (1, 1))[0] * EMU_PER_MM),
                dy=int(image.get('offset_mm', (1, 1))[1] * EMU_PER_MM),
                cx=int(image['size_mm'][0] * EMU_PER_MM), cy=int(image['size_mm'][1] * EMU_PER_MM)))
    parts.append(u'</xdr:wsDr>')
    return u''.join(parts)


_Style = collections.namedtuple(str('_Style'), str('bold color size font fill border border_color halign wrap'))


def style(bold=False, color=None, size=10, font=u'Arial', fill=None, border=False,
          border_color=u'E0E0E0', halign=None, wrap=False):
    """Cell style for write_styled_xlsx; colours are RGB hex such as 'FF5F00'."""
    return _Style(bold, color, size, font, fill, border, border_color, halign, wrap)


class StyledCell(object):
    def __init__(self, value, cell_style=None):
        self.value = value
        self.style = cell_style


def _argb(rgb):
    rgb = rgb.lstrip(u'#').upper()
    return rgb if len(rgb) == 8 else u'FF' + rgb


class _StyleBook(object):
    def __init__(self):
        self.fonts, self.fills, self.borders, self.xfs = [], [u'none', u'gray125'], [None], []
        self.index = {}
        self.of(style())

    @staticmethod
    def _slot(items, item):
        if item not in items:
            items.append(item)
        return items.index(item)

    def of(self, st):
        if st not in self.index:
            font = self._slot(self.fonts, (st.font, st.size, st.bold, st.color))
            fill = self._slot(self.fills, st.fill) if st.fill else 0
            border = self._slot(self.borders, st.border_color) if st.border else 0
            self.index[st] = len(self.xfs)
            self.xfs.append((font, fill, border, st.halign, st.wrap))
        return self.index[st]

    def xml(self):
        fonts = u''.join(
            u'<font>{}<sz val="{}"/>{}<name val="{}"/></font>'.format(
                u'<b/>' if bold else u'', size, u'<color rgb="{}"/>'.format(_argb(color)) if color else u'',
                _esc(name)) for name, size, bold, color in self.fonts)
        fills = u''.join(
            u'<fill><patternFill patternType="{}"/></fill>'.format(f) if f in (u'none', u'gray125') else
            u'<fill><patternFill patternType="solid"><fgColor rgb="{0}"/><bgColor indexed="64"/></patternFill>'
            u'</fill>'.format(_argb(f)) for f in self.fills)
        edge = u'<{0} style="thin"><color rgb="{1}"/></{0}>'
        borders = u''.join(
            u'<border><left/><right/><top/><bottom/><diagonal/></border>' if c is None else
            u'<border>{}<diagonal/></border>'.format(u''.join(edge.format(s, _argb(c)) for s in
                                                              (u'left', u'right', u'top', u'bottom')))
            for c in self.borders)
        xfs = []
        for font, fill, border, halign, wrap in self.xfs:
            align = u'<alignment vertical="center"{}{}/>'.format(
                u' horizontal="{}"'.format(halign) if halign else u'', u' wrapText="1"' if wrap else u'')
            xfs.append(u'<xf numFmtId="0" fontId="{}" fillId="{}" borderId="{}" xfId="0" applyFont="1" '
                       u'applyFill="1" applyBorder="1" applyAlignment="1">{}</xf>'.format(font, fill, border, align))
        return (u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                u'<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                u'<fonts count="{}">{}</fonts><fills count="{}">{}</fills><borders count="{}">{}</borders>'
                u'<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                u'<cellXfs count="{}">{}</cellXfs>'
                u'<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
                u'</styleSheet>').format(len(self.fonts), fonts, len(self.fills), fills, len(self.borders),
                                         borders, len(self.xfs), u''.join(xfs))


def write_styled_xlsx(path, sheet_name, rows, widths=None, merges=(), freeze=None, heights=None):
    """
    One styled sheet. rows: lists of plain values or StyledCell; widths: characters per column;
    merges: ['A1:N1']; freeze: first unfrozen cell such as 'A4'; heights: {row index: points}.
    """
    book = _StyleBook()
    heights = heights or {}
    parts = [u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             u'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    if freeze:
        match = re.match(r'^([A-Z]+)(\d+)$', freeze)
        cols = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(match.group(1)))) - 1
        top = int(match.group(2)) - 1
        pane = u'<pane{}{} topLeftCell="{}" activePane="{}" state="frozen"/>'.format(
            u' xSplit="{}"'.format(cols) if cols else u'', u' ySplit="{}"'.format(top) if top else u'', freeze,
            u'bottomRight' if cols and top else (u'bottomLeft' if top else u'topRight'))
        parts.append(u'<sheetViews><sheetView workbookViewId="0">{}</sheetView></sheetViews>'.format(pane))
    if widths:
        parts.append(u'<cols>' + u''.join(
            u'<col min="{0}" max="{0}" width="{1}" customWidth="1"/>'.format(i + 1, w)
            for i, w in enumerate(widths)) + u'</cols>')
    parts.append(u'<sheetData>')
    for r, row in enumerate(rows):
        attrs = u' ht="{}" customHeight="1"'.format(heights[r]) if r in heights else u''
        parts.append(u'<row r="{}"{}>'.format(r + 1, attrs))
        for c, item in enumerate(row):
            value, st = (item.value, item.style) if isinstance(item, StyledCell) else (item, None)
            parts.append(_cell(u'{}{}'.format(column_letter(c), r + 1), value, book.of(st or style())))
        parts.append(u'</row>')
    parts.append(u'</sheetData>')
    if merges:
        parts.append(u'<mergeCells count="{}">{}</mergeCells>'.format(
            len(merges), u''.join(u'<mergeCell ref="{}"/>'.format(m) for m in merges)))
    parts.append(u'</worksheet>')
    z = zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED)
    try:
        z.writestr('[Content_Types].xml', _CONTENT_TYPES.format(drawing=u'').encode('utf-8'))
        z.writestr('_rels/.rels', _ROOT_RELS.encode('utf-8'))
        z.writestr('xl/workbook.xml', _WORKBOOK.format(name=_esc(sheet_name[:31])).encode('utf-8'))
        z.writestr('xl/_rels/workbook.xml.rels', _WORKBOOK_RELS.encode('utf-8'))
        z.writestr('xl/styles.xml', book.xml().encode('utf-8'))
        z.writestr('xl/worksheets/sheet1.xml', u''.join(parts).encode('utf-8'))
    finally:
        z.close()
    return path


def write_xlsx(path, sheet_name, rows, widths=None, heights=None, header_rows=(0,), images=None):
    """
    rows: list of lists (text / numbers); widths: column widths (characters); heights:
    {row index: points}; images: [{'row', 'col' (0-based), 'png' (bytes), 'size_mm': (w, h),
    'offset_mm': (x, y)}].
    """
    images = images or []
    heights = heights or {}
    z = zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED)
    try:
        drawing_type = (u'<Override PartName="/xl/drawings/drawing1.xml" ContentType='
                        u'"application/vnd.openxmlformats-officedocument.drawing+xml"/>\n') if images else u''
        z.writestr('[Content_Types].xml', _CONTENT_TYPES.format(drawing=drawing_type).encode('utf-8'))
        z.writestr('_rels/.rels', _ROOT_RELS.encode('utf-8'))
        z.writestr('xl/workbook.xml', _WORKBOOK.format(name=_esc(sheet_name[:31])).encode('utf-8'))
        z.writestr('xl/_rels/workbook.xml.rels', _WORKBOOK_RELS.encode('utf-8'))
        z.writestr('xl/styles.xml', _STYLES.encode('utf-8'))
        z.writestr('xl/worksheets/sheet1.xml',
                   _sheet_xml(rows, widths, heights, set(header_rows), bool(images)).encode('utf-8'))
        if images:
            z.writestr('xl/worksheets/_rels/sheet1.xml.rels', (
                u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                u'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                u'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                u'relationships/drawing" Target="../drawings/drawing1.xml"/></Relationships>').encode('utf-8'))
            z.writestr('xl/drawings/drawing1.xml', _drawing_xml(images).encode('utf-8'))
            rels = [u'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    u'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
            media = {}                      # one file per distinct picture, however many rows show it
            for n, image in enumerate(images, start=1):
                key = image['png']
                if key not in media:
                    media[key] = len(media) + 1
                    z.writestr('xl/media/image{}.png'.format(media[key]), key)
                rels.append(u'<Relationship Id="rId{0}" Type="http://schemas.openxmlformats.org/'
                            u'officeDocument/2006/relationships/image" Target="../media/image{1}.png"/>'.format(
                                n, media[key]))
            rels.append(u'</Relationships>')
            z.writestr('xl/drawings/_rels/drawing1.xml.rels', u''.join(rels).encode('utf-8'))
    finally:
        z.close()
    return path
