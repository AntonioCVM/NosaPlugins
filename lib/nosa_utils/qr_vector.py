# -*- coding: utf-8 -*-
"""Geometry of the NOSA QR code as vector shapes (dots, rings, logo) for CAD-safe titleblocks. Pure Python."""

import math

from nosa_utils import qr_encoder

# Revit refuses any curve shorter than Application.ShortCurveTolerance (0.7804 mm).
MIN_CURVE_MM = 0.85
MIN_DOT_RADIUS_MM = 0.26
MIN_MODULE_MM = 0.575
DOT_FACTOR = 0.45
LOGO_WIDTHS_IN_MODULES = (9.0, 8.0, 7.0, 6.0)
LOGO_CLEARANCE_MODULES = 0.6
LOGO_CIRCUMRADIUS = 0.57  # farthest logo corner from its centre, in logo widths
ECC_ORDER = (u'M', u'L')
ECC_SAFETY_CODEWORDS = 1  # damaged codewords kept in reserve per block
SLOT_MM = 24.0
MARGIN_MM = 0.5  # white border kept inside the titleblock slot
CODE_MM = SLOT_MM - 2 * MARGIN_MM

_LOGO_SIZE = 303.0
# NOSA logo traced from nosa_logo.png (303 px, y down), corners sharpened.
_LOGO = (
    (122.0, 0.0), (0.0, 67.1), (0.0, 234.9), (122.0, 302.3), (122.0, 149.0), (180.0, 216.75),
    (225.5, 191.7), (225.5, 71.1), (260.7, 91.0), (260.7, 211.0), (180.0, 256.4), (180.0, 302.3),
    (302.4, 234.9), (302.4, 67.3), (180.0, 0.0), (180.0, 153.0), (122.0, 85.2), (76.6, 110.0),
    (76.6, 230.9), (41.25, 211.0), (41.25, 91.0), (122.0, 45.6),
)


def _area(points):
    return 0.5 * sum(points[i][0] * points[(i + 1) % len(points)][1]
                     - points[(i + 1) % len(points)][0] * points[i][1] for i in range(len(points)))


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _segments_cross(p1, p2, p3, p4):
    d1, d2 = _cross(p3, p4, p1), _cross(p3, p4, p2)
    d3, d4 = _cross(p1, p2, p3), _cross(p1, p2, p4)
    return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 != 0 and d2 != 0 and d3 != 0 and d4 != 0


def _distance_to_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = dx * dx + dy * dy
    t = 0.0 if not length else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def is_simple(points, clearance=0.0):
    """True when no two edges cross and no vertex comes within `clearance` of a non-adjacent edge."""
    n = len(points)
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or (i + 1) % n == j:
                continue
            c, d = points[j], points[(j + 1) % n]
            if _segments_cross(a, b, c, d):
                return False
            if clearance and min(_distance_to_segment(a, c, d), _distance_to_segment(b, c, d),
                                 _distance_to_segment(c, a, b), _distance_to_segment(d, a, b)) < clearance:
                return False
    return True


def lengthen_short_edges(points, minimum, passes=2000):
    """Move whole edges sideways (directions kept) by the least amount that makes every edge `minimum` long.

    Each edge lies on a line n.x = offset; a vertex is where two neighbouring lines meet, so an edge length is
    linear in the offsets of its two neighbours. The closest offsets that satisfy all lengths are found by
    Hildreth's projection. Returns None when it does not settle.
    """
    n = len(points)
    directions, normals = [], []
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        d = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        directions.append(d)
        normals.append((-d[1], d[0]))
    offsets = [normals[i][0] * points[i][0] + normals[i][1] * points[i][1] for i in range(n)]

    def vertex_terms(i):
        # vertex i joins edge i-1 and edge i: V = inverse([n_{i-1}; n_i]) . (o_{i-1}, o_i)
        (a, b), (c, d) = normals[i - 1], normals[i]
        det = a * d - b * c
        if abs(det) < 1e-9:
            return None
        return ((d / det, -b / det), (-c / det, a / det))  # rows for x and y

    terms = [vertex_terms(i) for i in range(n)]
    if any(t is None for t in terms):
        return None
    rows = []
    for i in range(n):
        prev_t, next_t = terms[i], terms[(i + 1) % n]
        dx, dy = directions[i]
        row = [0.0] * n
        # V_i = (xr0*o_{i-1} + xr1*o_i, yr0*o_{i-1} + yr1*o_i); V_{i+1} uses o_i and o_{i+1}
        row[i - 1] += -(dx * prev_t[0][0] + dy * prev_t[1][0])
        row[i] += -(dx * prev_t[0][1] + dy * prev_t[1][1]) + (dx * next_t[0][0] + dy * next_t[1][0])
        row[(i + 1) % n] += dx * next_t[0][1] + dy * next_t[1][1]
        rows.append(row)
    norms = [sum(v * v for v in r) or 1.0 for r in rows]
    lam = [0.0] * n
    current = list(offsets)
    for _ in range(passes):
        for k in range(n):
            length = sum(rows[k][j] * current[j] for j in range(n))
            step = max(-lam[k], (minimum - length) / norms[k])
            if step:
                lam[k] += step
                for j in range(n):
                    current[j] += step * rows[k][j]
        if max(minimum - sum(rows[k][j] * current[j] for j in range(n)) for k in range(n)) < 1e-7:
            break
    else:
        return None
    result = []
    for i in range(n):
        (xa, xb), (ya, yb) = terms[i]
        result.append((xa * current[i - 1] + xb * current[i], ya * current[i - 1] + yb * current[i]))
    return result


def logo_polygon(width_mm):
    """The logo outline centred on (0, 0), y up, `width_mm` wide, every edge long enough for Revit; None if it cannot be."""
    scale = width_mm / _LOGO_SIZE
    relaxed = lengthen_short_edges([(x * scale, y * scale) for x, y in _LOGO], MIN_CURVE_MM)
    if relaxed is None:
        return None
    original = abs(_area([(x * scale, y * scale) for x, y in _LOGO]))
    if not (0.9 <= abs(_area(relaxed)) / original <= 1.1) or not is_simple(relaxed, clearance=0.25):
        return None
    half = _LOGO_SIZE / 2.0 * scale
    return [(x - half, half - y) for x, y in relaxed]


_ROUNDED = (1, 2, 12, 13)  # the four outer corners that are rounded in nosa_logo.png
_ROUND_RADIUS = 22.0  # their radius in nosa_logo.png pixels


def _rounded_corner(prev, corner, nxt, radius):
    """(tangent in, arc middle, tangent out) of a corner rounded with `radius`, or None if it does not fit."""
    ux, uy = prev[0] - corner[0], prev[1] - corner[1]
    vx, vy = nxt[0] - corner[0], nxt[1] - corner[1]
    lu, lv = math.hypot(ux, uy), math.hypot(vx, vy)
    ux, uy, vx, vy = ux / lu, uy / lu, vx / lv, vy / lv
    half = math.acos(max(-1.0, min(1.0, ux * vx + uy * vy))) / 2.0  # half the inner angle
    tangent = radius / math.tan(half)
    if tangent > 0.45 * min(lu, lv):
        return None
    bx, by = ux + vx, uy + vy
    lb = math.hypot(bx, by)
    centre_distance = radius / math.sin(half)
    cx, cy = corner[0] + bx / lb * centre_distance, corner[1] + by / lb * centre_distance
    mx, my = cx - bx / lb * radius, cy - by / lb * radius
    return ((corner[0] + ux * tangent, corner[1] + uy * tangent), (mx, my),
            (corner[0] + vx * tangent, corner[1] + vy * tangent))


def logo_shape(width_mm):
    """(points, arcs: edge index -> arc middle) of the logo, outer corners rounded as far as Revit allows; None if impossible."""
    sharp = logo_polygon(width_mm)
    if sharp is None:
        return None
    scale = width_mm / _LOGO_SIZE
    points, arcs = [], {}
    n = len(sharp)
    for i in range(n):
        corner = sharp[i]
        if i in _ROUNDED:
            prev, nxt = sharp[i - 1], sharp[(i + 1) % n]
            ux, uy = prev[0] - corner[0], prev[1] - corner[1]
            vx, vy = nxt[0] - corner[0], nxt[1] - corner[1]
            lengths = math.hypot(ux, uy) * math.hypot(vx, vy)
            turn = math.pi - math.acos(max(-1.0, min(1.0, (ux * vx + uy * vy) / lengths))) if lengths else 0.0
            if turn < 1e-6:
                points.append(corner)
                continue
            radius = max(_ROUND_RADIUS * scale, MIN_CURVE_MM / turn)
            rounded = _rounded_corner(prev, corner, nxt, radius)
            if rounded is not None:
                arcs[len(points)] = rounded[1]
                points.extend((rounded[0], rounded[2]))
                continue
        points.append(corner)
    for i in range(len(points)):
        a, b = points[i], points[(i + 1) % len(points)]
        if i not in arcs and math.hypot(b[0] - a[0], b[1] - a[1]) < MIN_CURVE_MM - 1e-9:
            return sharp, {}  # a straight piece left too short for Revit: keep the sharp corners
    return points, arcs


def damaged_codewords(layout, clear_radius):
    """Per block, how many codewords lose a module when the middle `clear_radius` (in modules) is cleared."""
    size = len(layout['modules'])
    middle = size / 2.0
    touched = set()
    for row in range(size):
        for col in range(size):
            if layout['codeword_at'][row][col] is not None and \
                    math.hypot(col + 0.5 - middle, row + 0.5 - middle) <= clear_radius:
                touched.add(layout['codeword_at'][row][col])
    counts = [0] * layout['blocks']
    for codeword in touched:
        counts[layout['block_of'][codeword]] += 1
    return counts


def _survivable(layout, clear_radius):
    allowed = layout['ec_per_block'] // 2 - ECC_SAFETY_CODEWORDS
    return all(count <= allowed for count in damaged_codewords(layout, clear_radius))


def _in_finder(row, col, size):
    return (row < 7 and (col < 7 or col >= size - 7)) or (row >= size - 7 and col < 7)


class Plan(object):
    def __init__(self, ok, message=u'', modules=0, ecc=u'', module_mm=0.0, geometry=None):
        self.ok, self.message, self.modules, self.ecc = ok, message, modules, ecc
        self.module_mm, self.geometry = module_mm, geometry


def _largest_size(modules):
    """Largest QR side (17 + 4 * version) that is at most `modules`."""
    return max(21, 17 + 4 * ((int(modules) - 17) // 4))


def plan(text, size_mm=CODE_MM):
    """Choose error correction, logo size and shapes for `text`, or say why a vector code is not possible."""
    last_modules = 0
    chosen = None
    for ecc in ECC_ORDER:
        try:
            layout = qr_encoder.encode_layout(text, ecc)
        except qr_encoder.QRDataTooLong:
            continue
        last_modules = len(layout['modules'])
        if size_mm / last_modules >= MIN_MODULE_MM:
            chosen = layout
            break
    if chosen is None:
        biggest = _largest_size(size_mm / MIN_MODULE_MM)
        return Plan(False, u'This link needs {0}×{0} modules; a vector code fits {1}×{1} in {2:g} mm. '
                           u'Use a shorter link.'.format(last_modules or u'more', biggest, size_mm),
                    modules=last_modules)
    n = len(chosen['modules'])
    module = size_mm / float(n)
    logo, clear = None, 0.0
    for width in LOGO_WIDTHS_IN_MODULES:
        radius = LOGO_CIRCUMRADIUS * width + LOGO_CLEARANCE_MODULES
        shape = logo_shape(width * module)
        if shape is not None and _survivable(chosen, radius):
            logo, clear = shape, radius
            break
    return Plan(True, modules=n, ecc=chosen['ecc'], module_mm=module,
                geometry=_geometry(chosen, size_mm, module, logo, clear))


def _geometry(layout, size_mm, module, logo, clear):
    matrix = layout['modules']
    n = len(matrix)
    half = size_mm / 2.0
    radius = max(DOT_FACTOR * module, MIN_DOT_RADIUS_MM)

    def point(col, row):
        return (-half + col * module, half - row * module)

    dots = []
    for row in range(n):
        for col in range(n):
            if matrix[row][col] and not _in_finder(row, col, n) and \
                    math.hypot(col + 0.5 - n / 2.0, row + 0.5 - n / 2.0) > clear:
                x, y = point(col + 0.5, row + 0.5)
                dots.append((x, y, radius))
    rings, eyes = [], []
    for col, row in ((3.5, 3.5), (n - 3.5, 3.5), (3.5, n - 3.5)):
        x, y = point(col, row)
        rings.append((x, y, 3.3 * module, 2.5 * module))
        eyes.append((x, y, 1.5 * module))
    return {'size_mm': size_mm, 'module_mm': module, 'modules': n, 'ecc': layout['ecc'],
            'dots': dots, 'rings': rings, 'eyes': eyes,
            'logo': logo[0] if logo else None, 'logo_arcs': logo[1] if logo else {},
            'logo_width_mm': (max(p[0] for p in logo[0]) - min(p[0] for p in logo[0])) if logo else 0.0}


def arc_points(start, middle, end, steps=12):
    """Points along the circular arc start-middle-end (end excluded), for previews."""
    ax, ay = start
    bx, by = middle
    cx, cy = end
    d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [start]
    ox = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    oy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    r = math.hypot(ax - ox, ay - oy)
    a0, am, a1 = (math.atan2(p[1] - oy, p[0] - ox) for p in (start, middle, end))

    def ccw(a, b):
        return (b - a) % (2 * math.pi)
    sweep = ccw(a0, a1) if ccw(a0, am) < ccw(a0, a1) else -ccw(a1, a0)
    return [(ox + r * math.cos(a0 + sweep * k / float(steps)), oy + r * math.sin(a0 + sweep * k / float(steps)))
            for k in range(steps)]


def outline(geometry, steps=12):
    """The logo outline with its arcs as short segments, for previews; [] when there is no logo."""
    points = geometry.get('logo') or []
    arcs = geometry.get('logo_arcs') or {}
    result = []
    for i, point in enumerate(points):
        if i in arcs:
            result.extend(arc_points(point, arcs[i], points[(i + 1) % len(points)], steps))
        else:
            result.append(point)
    return result
