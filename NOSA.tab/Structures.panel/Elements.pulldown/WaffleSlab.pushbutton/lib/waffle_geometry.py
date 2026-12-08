# -*- coding: utf-8 -*-
"""Pure-Python 2D helpers for WaffleSlab boundaries (no Revit imports)."""
import math

_EPS = 1e-9
_ARC_MIN_STEPS = 8
_ARC_MAX_STEPS = 720


def arc_steps(radius, angle, tol):
    """Chord count so the sagitta of each chord on the arc stays within tol."""
    angle = abs(angle)
    if radius <= 0 or tol >= radius:
        return _ARC_MIN_STEPS
    max_angle = 2.0 * math.acos(1.0 - tol / radius)
    if max_angle <= 0:
        return _ARC_MAX_STEPS
    steps = int(math.ceil(angle / max_angle))
    return max(2, min(_ARC_MAX_STEPS, steps))


def _close(p, q, tol):
    dx = p[0] - q[0]
    dy = p[1] - q[1]
    return dx * dx + dy * dy <= tol * tol


def _node_index(nodes, pt, tol):
    for k, node in enumerate(nodes):
        if _close(node, pt, tol):
            return k
    nodes.append(pt)
    return len(nodes) - 1


def chain_loops(segments, tol):
    """Group segments into closed loops of (index, reversed); None if any segment cannot close."""
    if not segments:
        return None
    nodes = []
    ends = []
    incident = {}
    for i, seg in enumerate(segments):
        a = _node_index(nodes, seg[0], tol)
        b = _node_index(nodes, seg[1], tol)
        ends.append((a, b))
        incident.setdefault(a, []).append(i)
        incident.setdefault(b, []).append(i)
    for segs in incident.values():
        if len(segs) != 2:
            return None

    used = [False] * len(segments)
    loops = []
    for start in range(len(segments)):
        if used[start]:
            continue
        used[start] = True
        loop = [(start, False)]
        start_node = ends[start][0]
        current = ends[start][1]
        while current != start_node:
            nxt = None
            for j in incident[current]:
                if not used[j]:
                    nxt = j
                    break
            if nxt is None:
                return None
            used[nxt] = True
            a, b = ends[nxt]
            if a == current:
                loop.append((nxt, False))
                current = b
            else:
                loop.append((nxt, True))
                current = a
        loops.append(loop)
    return loops


def polygon_area(poly):
    """Signed shoelace area (positive when counter-clockwise)."""
    n = len(poly)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        total += x0 * y1 - x1 * y0
    return total / 2.0


def _orient(a, b, c):
    v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    if v > _EPS:
        return 1
    if v < -_EPS:
        return -1
    return 0


def _on_segment(a, b, p):
    return (min(a[0], b[0]) - _EPS <= p[0] <= max(a[0], b[0]) + _EPS and
            min(a[1], b[1]) - _EPS <= p[1] <= max(a[1], b[1]) + _EPS)


def segments_intersect(p1, p2, q1, q2):
    """True if segments p1-p2 and q1-q2 cross, touch or overlap."""
    o1 = _orient(p1, p2, q1)
    o2 = _orient(p1, p2, q2)
    o3 = _orient(q1, q2, p1)
    o4 = _orient(q1, q2, p2)
    if o1 != o2 and o3 != o4:
        return True
    if o1 == 0 and _on_segment(p1, p2, q1):
        return True
    if o2 == 0 and _on_segment(p1, p2, q2):
        return True
    if o3 == 0 and _on_segment(q1, q2, p1):
        return True
    if o4 == 0 and _on_segment(q1, q2, p2):
        return True
    return False


def point_in_polygon(x, y, poly):
    """Ray-casting test; False for a degenerate polygon."""
    if not poly or len(poly) < 3:
        return False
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


def rect_inside_region(xmin, ymin, xmax, ymax, outer, holes):
    """True if the axis-aligned rectangle lies inside outer and clear of every hole."""
    if not outer or len(outer) < 3:
        return False
    holes = list(holes or [])
    corners = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)]
    for cx, cy in corners:
        if not point_in_polygon(cx, cy, outer):
            return False
        for hole in holes:
            if point_in_polygon(cx, cy, hole):
                return False

    rect_edges = [(corners[k], corners[(k + 1) % 4]) for k in range(4)]
    for poly in [outer] + holes:
        n = len(poly)
        for i in range(n):
            a = poly[i]
            b = poly[(i + 1) % n]
            if (xmin - _EPS <= a[0] <= xmax + _EPS and
                    ymin - _EPS <= a[1] <= ymax + _EPS):
                return False
            if (max(a[0], b[0]) < xmin - _EPS or min(a[0], b[0]) > xmax + _EPS or
                    max(a[1], b[1]) < ymin - _EPS or min(a[1], b[1]) > ymax + _EPS):
                continue
            for r0, r1 in rect_edges:
                if segments_intersect(a, b, r0, r1):
                    return False
    return True


def rect_circle_overlap(xmin, ymin, xmax, ymax, cx, cy, r):
    """True if the rectangle reaches inside the circle; exactly touching is not an overlap."""
    nx = min(max(cx, xmin), xmax)
    ny = min(max(cy, ymin), ymax)
    dx = cx - nx
    dy = cy - ny
    return math.sqrt(dx * dx + dy * dy) < r - _EPS


def plan_voids(outer_poly, hole_polys, min_x, max_x, min_y, max_y,
               grid, void_dim, rib, clearance_pad, touch_eps, zones):
    """Void centres on the grid inside the region, clear of the edges by one rib and of every (cx, cy, r) zone."""
    margin = rib + (void_dim / 2.0)
    half = void_dim / 2.0 + rib
    half += clearance_pad
    half -= touch_eps
    half_void = void_dim / 2.0
    zones = list(zones or [])

    centres = []
    y = min_y + grid / 2.0 + margin
    while y < max_y - margin:
        x = min_x + grid / 2.0 + margin
        while x < max_x - margin:
            if rect_inside_region(x - half, y - half, x + half, y + half,
                                  outer_poly, hole_polys):
                in_zone = False
                for cx, cy, r in zones:
                    if rect_circle_overlap(x - half_void, y - half_void,
                                           x + half_void, y + half_void, cx, cy, r):
                        in_zone = True
                        break
                if not in_zone:
                    centres.append((x, y))
            x += grid
        y += grid
    return centres


def _edges_intersect(a, b):
    """True if any edge of polygon a crosses, touches or overlaps any edge of polygon b."""
    na = len(a)
    nb = len(b)
    for i in range(na):
        p1 = a[i]
        p2 = a[(i + 1) % na]
        pxmin = min(p1[0], p2[0]) - _EPS
        pxmax = max(p1[0], p2[0]) + _EPS
        pymin = min(p1[1], p2[1]) - _EPS
        pymax = max(p1[1], p2[1]) + _EPS
        for j in range(nb):
            q1 = b[j]
            q2 = b[(j + 1) % nb]
            if (max(q1[0], q2[0]) < pxmin or min(q1[0], q2[0]) > pxmax or
                    max(q1[1], q2[1]) < pymin or min(q1[1], q2[1]) > pymax):
                continue
            if segments_intersect(p1, p2, q1, q2):
                return True
    return False


def polygon_inside_polygon(inner, outer):
    """True if inner lies strictly inside outer without touching its edges."""
    if not inner or not outer or len(inner) < 3 or len(outer) < 3:
        return False
    for x, y in inner:
        if not point_in_polygon(x, y, outer):
            return False
    return not _edges_intersect(inner, outer)


def polygons_overlap(a, b):
    """True if the polygons cross, touch, or one contains the other."""
    if not a or not b or len(a) < 3 or len(b) < 3:
        return False
    if _edges_intersect(a, b):
        return True
    for x, y in a:
        if point_in_polygon(x, y, b):
            return True
    for x, y in b:
        if point_in_polygon(x, y, a):
            return True
    return False
