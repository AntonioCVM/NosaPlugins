# -*- coding: utf-8 -*-
"""NOSA styled QR code: round dots, orange finders and centred logo, drawn with WPF.

The symbol comes from nosa_utils.qr_encoder, so no external Python, package or
System.Drawing is needed and the same code runs on IronPython and CPython.
"""
import math
import os
import re
import tempfile

from nosa_utils import qr_encoder
from nosa_utils.telemetry import log_swallowed
_LOG = u'qrcode'

# Revit names the ImageType after the file, which is how the titleblock update recognises it.
QR_FILE_NAME = u'NOSA_QR.png'
_TEMP_PREFIX = 'nosa_qr_'
_LOGO_PATH = os.path.join(os.path.dirname(__file__), 'nosa_logo.png')

ORANGE = (255, 95, 0)
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)


def layout(matrix, size_mm=24, dpi=1200):
    """Geometry of the design, in pixels of the 2x supersampled canvas."""
    n = len(matrix)
    canvas = max(480, _nearest(size_mm / 25.4 * dpi * 2))
    target = max(240, _nearest(size_mm / 25.4 * dpi))
    pad = max(8, canvas // 40)
    module = (canvas - 2 * pad) / float(n)

    def centre(index):
        return pad + (index + 0.5) * module

    def in_finder(row, col):
        return (row < 7 and (col < 7 or col >= n - 7)) or (row >= n - 7 and col < 7)

    circles = [(centre(col), centre(row), module * 0.42, BLACK)
               for row in range(n) for col in range(n)
               if matrix[row][col] and not in_finder(row, col)]
    for row, col in ((3, 3), (3, n - 4), (n - 4, 3)):
        for radius, colour in ((3.3, ORANGE), (2.5, WHITE), (1.5, BLACK)):
            circles.append((centre(col), centre(row), module * radius, colour))

    middle = canvas / 2.0
    logo_diameter = module * 7.0
    circles.append((middle, middle, logo_diameter * 0.56, WHITE))
    side = max(4, _nearest(logo_diameter * 0.88))
    corner = _nearest(middle - side / 2.0)
    return {'canvas': canvas, 'target': target, 'circles': circles,
            'logo': (corner, corner, side), 'logo_diameter': logo_diameter}


_LINK_ID = re.compile(r'([?&])e=[^&#]*(&|$)')


def strip_link_id(url):
    """The URL without its `e=` query parameter (SharePoint link id); unchanged when it has none."""
    def drop(match):
        return match.group(1) if match.group(2) == u'&' else u''
    stripped = _LINK_ID.sub(drop, url, count=1)
    return stripped.rstrip(u'?&') if stripped != url else url


def module_count(text, ecc=u'M'):
    """Modules per side of the symbol that `text` needs."""
    return len(qr_encoder.encode(text, ecc))


def _nearest(value):
    """Round half up on every engine: round() differs between Python 2 and 3."""
    return int(math.floor(value + 0.5))


def generate_nosa_qr(text, size_mm=24, dpi=1200, ecc=u'M'):
    """Write the QR code to a new temporary PNG and return its path (release it with discard)."""
    shapes = layout(qr_encoder.encode(text, ecc), size_mm, dpi)
    folder = tempfile.mkdtemp(prefix=_TEMP_PREFIX)
    path = os.path.join(folder, QR_FILE_NAME)
    try:
        _render(shapes, path, dpi)
    except Exception:
        discard(path)
        raise
    return path


def generate_vector_preview(geometry, dpi=1200):
    """PNG of a qr_vector geometry, drawn like the shapes that go into the titleblock; release it with discard."""
    size_mm = geometry['size_mm']
    canvas = max(480, _nearest(size_mm / 25.4 * dpi * 2))
    target = max(240, _nearest(size_mm / 25.4 * dpi))
    pad = max(8, canvas // 40)
    scale = (canvas - 2 * pad) / float(size_mm)
    middle = canvas / 2.0

    def px(x, y):
        return (middle + x * scale, middle - y * scale)

    circles = [px(x, y) + (r * scale, BLACK) for x, y, r in geometry['dots']]
    for x, y, outer, inner in geometry['rings']:
        circles.append(px(x, y) + (outer * scale, ORANGE))
        circles.append(px(x, y) + (inner * scale, WHITE))
    circles.extend(px(x, y) + (r * scale, BLACK) for x, y, r in geometry['eyes'])
    polygons = []
    if geometry['logo']:
        polygons.append(([px(x, y) for x, y in geometry['logo']], ORANGE))
    shapes = {'canvas': canvas, 'target': target, 'circles': circles, 'polygons': polygons}
    folder = tempfile.mkdtemp(prefix=_TEMP_PREFIX)
    path = os.path.join(folder, QR_FILE_NAME)
    try:
        _render(shapes, path, dpi)
    except Exception:
        discard(path)
        raise
    return path


def discard(path):
    """Delete a PNG created by generate_nosa_qr, and its temporary folder."""
    folder = os.path.dirname(path)
    if not os.path.basename(folder).startswith(_TEMP_PREFIX):
        return
    try:
        if os.path.isfile(path):
            os.remove(path)
        os.rmdir(folder)
    except OSError:
        log_swallowed(_LOG, u'discard')


def _render(shapes, path, dpi):
    import clr
    clr.AddReference('PresentationCore')
    clr.AddReference('WindowsBase')
    from System.IO import FileMode, FileStream
    from System.Windows import Point, Rect
    from System.Windows.Media import Color, DrawingVisual, PixelFormats, SolidColorBrush
    from System.Windows.Media.Imaging import BitmapFrame, PngBitmapEncoder, RenderTargetBitmap

    brushes = {}
    for colour in (ORANGE, BLACK, WHITE):
        brushes[colour] = SolidColorBrush(Color.FromRgb(*colour))
        brushes[colour].Freeze()
    canvas, target = shapes['canvas'], shapes['target']

    visual = DrawingVisual()
    context = visual.RenderOpen()
    try:
        context.DrawRectangle(brushes[WHITE], None, Rect(0, 0, canvas, canvas))
        for x, y, radius, colour in shapes['circles']:
            context.DrawEllipse(brushes[colour], None, Point(x, y), radius, radius)
        for points, colour in shapes.get('polygons', ()):
            _fill_polygon(context, brushes[colour], points)
        if shapes.get('logo'):
            _draw_logo(context, shapes, brushes)
    finally:
        context.Close()
    large = RenderTargetBitmap(canvas, canvas, 96, 96, PixelFormats.Pbgra32)
    large.Render(visual)

    # Supersampling: scale the 2x canvas down to the final size with a high quality filter.
    side = target * 96.0 / dpi  # device independent units covering `target` pixels
    visual = DrawingVisual()
    context = visual.RenderOpen()
    try:
        context.DrawRectangle(brushes[WHITE], None, Rect(0, 0, side, side))
        context.DrawDrawing(_smooth_image(large, Rect(0, 0, side, side)))
    finally:
        context.Close()
    final = RenderTargetBitmap(target, target, dpi, dpi, PixelFormats.Pbgra32)
    final.Render(visual)

    encoder = PngBitmapEncoder()
    encoder.Frames.Add(BitmapFrame.Create(final))
    stream = FileStream(path, FileMode.Create)
    try:
        encoder.Save(stream)
    finally:
        stream.Close()


def _smooth_image(source, rect):
    from System.Windows.Media import BitmapScalingMode, DrawingGroup, ImageDrawing, RenderOptions
    group = DrawingGroup()
    RenderOptions.SetBitmapScalingMode(group, BitmapScalingMode.Fant)
    group.Children.Add(ImageDrawing(source, rect))
    return group


def _draw_logo(context, shapes, brushes):
    """Draw nosa_logo.png in the middle; fall back to a vector hexagon-N."""
    try:
        from System import Uri, UriKind
        from System.Windows import Rect
        from System.Windows.Media.Imaging import BitmapCacheOption, BitmapImage
        logo = BitmapImage()
        logo.BeginInit()
        logo.UriSource = Uri(_LOGO_PATH, UriKind.Absolute)
        logo.CacheOption = BitmapCacheOption.OnLoad
        logo.EndInit()
        x, y, side = shapes['logo']
        context.DrawDrawing(_smooth_image(logo, Rect(x, y, side, side)))
    except Exception:
        log_swallowed(_LOG, u'_draw_logo')
        middle = shapes['canvas'] / 2.0
        hexagon, letter = vector_logo(middle, middle, shapes['logo_diameter'])
        _fill_polygon(context, brushes[ORANGE], hexagon)
        for stroke in letter:
            _fill_polygon(context, brushes[WHITE], stroke)


def vector_logo(cx, cy, size):
    """(hexagon points, three polygons forming the letter N)."""
    radius = size * 0.5
    hexagon = [(cx + radius * math.cos(math.radians(30 + i * 60)),
                cy + radius * math.sin(math.radians(30 + i * 60))) for i in range(6)]
    half, bar = size * 0.28, size * 0.085
    x0, y0, x1, y1 = cx - half, cy - half, cx + half, cy + half
    letter = [
        [(x0, y0), (x0 + bar, y0), (x0 + bar, y1), (x0, y1)],
        [(x1 - bar, y0), (x1, y0), (x1, y1), (x1 - bar, y1)],
        [(x0, y0), (x0 + bar, y0), (x1, y1), (x1 - bar, y1)],
    ]
    return hexagon, letter


def _fill_polygon(context, brush, points):
    from System.Windows import Point
    from System.Windows.Media import StreamGeometry
    geometry = StreamGeometry()
    path = geometry.Open()
    try:
        path.BeginFigure(Point(*points[0]), True, True)
        for point in points[1:]:
            path.LineTo(Point(*point), True, False)
    finally:
        path.Close()
    context.DrawGeometry(brush, None, geometry)
