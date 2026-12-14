# -*- coding: utf-8 -*-
"""
NOSA.RebarAutomate — phase 11 tools, the parts without Revit: bars grouped by layer for visibility (T11.4), the
issue log of a drawing (T11.2) and the test for identical members (T11.3).
"""
from __future__ import absolute_import, division, print_function, unicode_literals
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)       # its siblings (rebar_batch, bar_schedules, rebar_bending) by name

# (key, label) in the order the window lists them
LAYER_GROUPS = (
    (u'T1', u'T1 - top outer layer'), (u'T2', u'T2 - top second layer'),
    (u'B1', u'B1 - bottom outer layer'), (u'B2', u'B2 - bottom second layer'),
    (u'N1', u'N1 - near face outer'), (u'N2', u'N2 - near face second'),
    (u'F1', u'F1 - far face outer'), (u'F2', u'F2 - far face second'),
    (u'UBAR', u'U-bars and edge bars'), (u'OPENING', u'Trimmers and diagonals'),
    (u'STARTER', u'Starters and dowels'), (u'LINK', u'Links and ties'),
)
_CODES = (u'T1', u'T2', u'B1', u'B2', u'N1', u'N2', u'F1', u'F2')


def layer_groups(layer, location):
    """The groups a bar falls in, from its NOSA layer and its location code (Comments: B1, T2, N1 ...)."""
    out = set()
    code = (location or u'').strip().upper()
    for c in _CODES:
        if code.startswith(c):
            out.add(c)
    lay = (layer or u'').strip().lower()
    if u'ubar' in lay or u'u_bar' in lay or u'edge' in lay or lay.startswith(u'closure'):
        out.add(u'UBAR')
    if lay.startswith((u'trimmer', u'diagonal', u'opening')):
        out.add(u'OPENING')
    if lay.startswith((u'dowel', u'starter')) or u'starter' in lay:
        out.add(u'STARTER')
    if u'link' in lay or u'stirrup' in lay or u'tie' in lay:
        out.add(u'LINK')
    return out


def parse_marks(text):
    """'01, 3 05' -> ['01', '3', '05']: the bar marks typed in the window."""
    return [m for m in (text or u'').replace(u';', u',').replace(u',', u' ').split() if m]


def mark_matches(mark, wanted):
    """A bar's mark is one of the typed ones; '1' finds '01', and 'S1-01' is found by '01' or 'S1-01'."""
    m = (mark or u'').strip().upper()
    if not m:
        return False
    tail = m.rsplit(u'-', 1)[-1]
    for w in wanted:
        w = w.strip().upper()
        if w in (m, tail) or (w.isdigit() and tail.isdigit() and int(w) == int(tail)):
            return True
    return False


def parse_partitions(text):
    """'Pile Cap 1; S1*' -> ['Pile Cap 1', 'S1*']: partitions are separated by ; , or a new line, so names keep their spaces."""
    return [p.strip() for p in (text or u'').replace(u'\n', u';').replace(u',', u';').split(u';') if p.strip()]


def partition_matches(partition, wanted):
    """A bar's Partition is one of the typed ones, ignoring case; a typed 'S1*' matches every partition starting S1."""
    p = (partition or u'').strip().upper()
    if not p:
        return False
    for w in wanted:
        w = w.strip().upper()
        if w.endswith(u'*'):
            if p.startswith(w[:-1]):                # a lone * is every named partition
                return True
        elif w == p:
            return True
    return False


STATUSES = (u'P', u'T', u'C')          # preliminary, tender, construction (SMDSC 4th ed. 4.5.1 status letter)


def next_revision(previous):
    """'' -> 'A', 'A' -> 'B', 'Z' -> 'AA': the next revision letter of a drawing's issues."""
    p = (previous or u'').strip().upper()
    if not p:
        return u'A'
    letters = [ord(ch) - 64 for ch in p if u'A' <= ch <= u'Z']
    n = 0
    for v in letters:
        n = n * 26 + v
    n += 1
    out = u''
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def snapshot_changes(before, after):
    """
    What changed between two issues of a drawing: before / after {mark: [number, size, length mm]}. Returns
    [text] - added, removed and changed marks, in mark order.
    """
    out = []
    before = dict((k, v) for k, v in before.items() if v and len(v) >= 3)
    after = dict((k, v) for k, v in after.items() if v and len(v) >= 3)
    for mark in sorted(set(before) | set(after), key=lambda m: (len(m), m)):
        a, b = before.get(mark), after.get(mark)
        if a is None:
            out.append(u'{} added ({} H{:g} x {:.0f})'.format(mark, b[0], float(b[1]), b[2]))
        elif b is None:
            out.append(u'{} removed'.format(mark))
        elif list(a) != list(b):
            bits = []
            for name, x, y in ((u'number', a[0], b[0]), (u'size', a[1], b[1]), (u'length', a[2], b[2])):
                if abs(float(x) - float(y)) > 0.5:
                    bits.append(u'{} {:g} -> {:g}'.format(name, float(x), float(y)))
            if bits:
                out.append(u'{} {}'.format(mark, u', '.join(bits)))
    return out


def steel_kg(size_mm, length_mm, number):
    """Nominal mass of bars: d squared over 162.2 kg per metre (BS 8666 / EN 10080 densities)."""
    return float(size_mm) ** 2 / 162.2 * float(length_mm) / 1000.0 * float(number)


def size_table(snapshot):
    """{size mm: [bars, metres, kg]} of one issue's {mark: [number, size, length mm]}."""
    out = {}
    for number, size, length in [v[:3] for v in snapshot.values() if v and len(v) >= 3]:
        row = out.setdefault(int(size), [0, 0.0, 0.0])
        row[0] += int(number)
        row[1] += number * length / 1000.0
        row[2] += steel_kg(size, length, number)
    return out


def revisions_of(issues):
    """The revision letters of a drawing's issue log, oldest first."""
    out = []
    for i in issues or []:
        if i.get('revision') and i['revision'] not in out:
            out.append(i['revision'])
    return out


def compare_revisions(issues, rev_a, rev_b):
    """Two issues of a drawing side by side: what changed by mark, the bars, metres and kg of each size in both."""
    by_rev = dict((i.get('revision'), i) for i in issues or [])
    a, b = by_rev.get(rev_a), by_rev.get(rev_b)
    if a is None or b is None:
        return None
    sa, sb = size_table(a.get('bars') or {}), size_table(b.get('bars') or {})
    sizes = [(s, sa.get(s, [0, 0.0, 0.0]), sb.get(s, [0, 0.0, 0.0])) for s in sorted(set(sa) | set(sb))]
    total = lambda table: [sum(r[k] for r in table.values()) for k in range(3)]
    return {'a': rev_a, 'b': rev_b, 'dates': (a.get('date', u''), b.get('date', u'')),
            'changes': snapshot_changes(a.get('bars') or {}, b.get('bars') or {}),
            'sizes': sizes, 'total_a': total(sa), 'total_b': total(sb)}


def comparison_markdown(drawing, cmp):
    """The comparison as markdown: the changed marks, then the sizes with the difference of each column."""
    lines = [u'### {} - revision {} to {}'.format(drawing, cmp['a'], cmp['b']), u'']
    lines.append(u'Issued {} and {}.'.format(*cmp['dates']))
    lines.append(u'')
    if cmp['changes']:
        lines.extend(u'- ' + c for c in cmp['changes'])
    else:
        lines.append(u'No mark changed.')
    lines.extend([u'', u'| Size | Bars {a} | Bars {b} | Diff | Metres {a} | Metres {b} | Diff | kg {a} | kg {b} | Diff |'
                  .format(a=cmp['a'], b=cmp['b']), u'|---|---|---|---|---|---|---|---|---|---|'])
    rows = [(u'H{}'.format(s), ra, rb) for s, ra, rb in cmp['sizes']] + \
           [(u'Total', cmp['total_a'], cmp['total_b'])]
    for name, ra, rb in rows:
        lines.append(u'| {} | {} | {} | {:+d} | {:.1f} | {:.1f} | {:+.1f} | {:.1f} | {:.1f} | {:+.1f} |'.format(
            name, ra[0], rb[0], int(rb[0] - ra[0]), ra[1], rb[1], round(rb[1] - ra[1], 1) + 0.0,
            ra[2], rb[2], round(rb[2] - ra[2], 1) + 0.0))
    lines.extend([u'', u'Nominal mass, d squared / 162.2 kg per metre; the issued schedules carry Revit\'s own weights.'])
    return u'\n'.join(lines)


def clash_summary(rows, limit=12):
    """The proposals of joint_apply.analyse as text: R1 shifts that can be applied and the bars left for review."""
    shifts = [r for r in rows if r.get('rule') == u'R1']
    review = [r for r in rows if r.get('rule') != u'R1']
    lines = [u'{} bar(s) clash with column bars at a joint: {} can be shifted, {} need review by hand.'.format(
        len(rows), len(shifts), len(review)), u'']
    for r in (shifts + review)[:limit]:
        what = (u'shift {:+.0f} mm'.format(r['shift_mm']) if r.get('rule') == u'R1' and r.get('shift_mm') is not None
                else u'review by hand')
        lines.append(u'Beam {} {} bar {} (y {:.0f} mm) at {}: {}'.format(
            r.get('beam', u'?'), r.get('layer', u''), r.get('mark') or u'?', r.get('y_mm', 0.0),
            u', '.join(r.get('supports') or []), what))
    if len(rows) > limit:
        lines.append(u'... and {} more.'.format(len(rows) - limit))
    return u'\n'.join(lines)


def compare_prints(stored, current, tol_mm=1.0):
    """
    Host geometry prints (lists of mm and a type id) of the hosts that carry bars: stored when they were
    reinforced / current. Returns {'changed': [ids], 'new': [ids] (no stored print), 'same': n}.
    """
    out = {'changed': [], 'new': [], 'same': 0}
    for key in sorted(current, key=lambda k: (len(str(k)), str(k))):
        old, now = (stored or {}).get(key), current[key]
        if old is None:
            out['new'].append(key)
        elif len(old) != len(now) or any(abs(float(a) - float(b)) > tol_mm for a, b in zip(old, now)):
            out['changed'].append(key)
        else:
            out['same'] += 1
    return out


def host_print(host):
    """A host's geometry as numbers: type id, bounding box and location line ends in mm. None when unreadable."""
    from nosa_utils.revit_helpers import get_id_value
    try:
        bb = host.get_BoundingBox(None)
        vals = [float(get_id_value(host.GetTypeId()))]
        for p in (bb.Min, bb.Max):
            vals.extend(round(c * 304.8, 1) for c in (p.X, p.Y, p.Z))
        loc = getattr(host, 'Location', None)
        curve = getattr(loc, 'Curve', None)
        if curve is not None:
            for i in (0, 1):
                q = curve.GetEndPoint(i)
                vals.extend(round(c * 304.8, 1) for c in (q.X, q.Y, q.Z))
        elif hasattr(loc, 'Rotation'):                  # a column or footing turned in place keeps its box
            vals.append(round(math.degrees(loc.Rotation), 1))
        return vals
    except Exception:  # nosa-lint: disable=NOSA006 - a host that cannot be read is never taken as changed
        return None


def host_bar_ids(doc, hosts):
    """{host id: set of the ids of the bars it carries} for these hosts."""
    from Autodesk.Revit.DB.Structure import RebarHostData
    from nosa_utils.revit_helpers import get_id_value
    out = {}
    for host in hosts:
        data = RebarHostData.GetRebarHostData(host)
        out[get_id_value(host.Id)] = set(get_id_value(r.Id) for r in data.GetRebarsInHost()) if data is not None else set()
    return out


def regenerated_hosts(before, after):
    """The host ids that carry bars they did not before: the ones a run really reinforced."""
    return [h for h, ids in after.items() if ids - before.get(h, set())]


def reinforced_hosts(doc):
    """{host id: element} of the hosts of the model's NOSA bars."""
    from nosa_utils.revit_helpers import get_id_value
    hosts = {}
    for r in model_rebars(doc):
        if not _text(r, u'NOSA_Rebar_Layer'):
            continue
        try:
            hid = get_id_value(r.GetHostId())
        except Exception:  # nosa-lint: disable=NOSA006 - a bar without a readable host is skipped
            continue
        if hid not in hosts:
            host = doc.GetElement(r.GetHostId())
            if host is not None:
                hosts[hid] = host
    return hosts


REQUIRED_LAYERS = (u'top', u'bottom', u'any', u'top_x', u'top_y', u'bottom_x', u'bottom_y', u'vertical', u'horizontal',
                   u'side')
_NOT_LONGITUDINAL = (u'stirrup', u'link', u'tie', u'dowel', u'ubar', u'u_bar', u'trimmer', u'starter', u'opening',
                     u'diagonal')


def _split_row(line, delimiter):
    """A CSV row's cells, honouring double quotes (a quoted cell may hold the delimiter)."""
    cells, cell, quoted = [], [], False
    for ch in line:
        if ch == u'"':
            quoted = not quoted
        elif ch == delimiter and not quoted:
            cells.append(u''.join(cell).strip())
            cell = []
        else:
            cell.append(ch)
    cells.append(u''.join(cell).strip())
    return cells


def parse_required(text):
    """
    The required steel of a calculation, one row per member and layer: 'member;layer;as_mm2' (',' also separates;
    with ';' the decimal comma is read; a cell may be "quoted"). member: an element id or its Mark. layer: top,
    bottom (the main bars of that face), any (every longitudinal layer together) or one layer by name (top_x,
    bottom_y, vertical ...). A row must have exactly three cells. Returns ([(member, layer, as_mm2)], [problem]).
    """
    rows, problems = [], []
    for n, line in enumerate((text or u'').splitlines(), 1):
        line = line.strip().lstrip(u'\ufeff')
        if not line:
            continue
        semicolon = u';' in line
        cells = _split_row(line, u';' if semicolon else u',')
        if cells[0].lower() in (u'member', u'element', u'id', u'host', u'mark') and not rows:
            continue                                       # the header
        if len(cells) != 3:
            problems.append(u'Line {}: expected exactly member, layer and required As (mm2), found {} cell(s).'.format(
                n, len(cells)))
            continue
        try:
            value = float(cells[2].replace(u',', u'.') if semicolon else cells[2])
        except ValueError:
            problems.append(u'Line {}: "{}" is not a number.'.format(n, cells[2]))
            continue
        layer = cells[1].lower() or u'any'
        if layer not in REQUIRED_LAYERS:
            problems.append(u'Line {}: layer "{}" is not one of {}.'.format(n, cells[1], u', '.join(REQUIRED_LAYERS)))
            continue
        if not cells[0] or value != value or value in (float('inf'), float('-inf')) or value < 0:
            problems.append(u'Line {}: a member and a finite, non-negative As are needed.'.format(n))
            continue
        rows.append((cells[0], layer, value))
    return rows, problems


def bar_area_mm2(size_mm, number):
    import math
    return math.pi * float(size_mm) ** 2 / 4.0 * float(number)


def layer_steel(have, layer):
    """
    The As of one required layer from {layer name: mm2}: top / bottom are the main bars of that face (for a mesh the
    stronger of its two directions, never their sum); any is every longitudinal layer together (links, dowels,
    U-bars, trimmers and diagonals are not longitudinal steel); any other name is that layer alone.
    """
    if layer == u'any':
        return sum(v for k, v in have.items() if not any(t in k for t in _NOT_LONGITUDINAL))
    if layer in (u'top', u'bottom'):
        return have.get(layer, 0.0) + max(have.get(layer + u'_x', 0.0), have.get(layer + u'_y', 0.0))
    return have.get(layer, 0.0)


def check_required(required, provided):
    """
    required: [(member, layer, as mm2)]; provided: {member: {layer: as mm2}, None (not found) or u'AMBIGUOUS' (a Mark
    carried by several members)}. Returns [{'member','layer','required','provided','status'}]: OK, SHORT, NO BARS,
    NOT FOUND, AMBIGUOUS.
    """
    out = []
    for member, layer, need in required:
        have = provided.get(member)
        if have is None or have == u'AMBIGUOUS':
            out.append({'member': member, 'layer': layer, 'required': need, 'provided': 0.0,
                        'status': u'NOT FOUND' if have is None else u'AMBIGUOUS'})
            continue
        got = layer_steel(have, layer)
        if need <= 0.0:
            status = u'OK'
        else:
            status = u'NO BARS' if got <= 0.0 else (u'OK' if got + 1e-6 >= need else u'SHORT')
        out.append({'member': member, 'layer': layer, 'required': need, 'provided': got, 'status': status})
    return out


def _md(text):
    for ch in (u'\\', u'|', u'*', u'_', u'`'):
        text = text.replace(ch, u'\\' + ch)
    return text


def required_markdown(results):
    """The comparison as markdown: the members short of steel first."""
    order = {u'SHORT': 0, u'NO BARS': 1, u'AMBIGUOUS': 2, u'NOT FOUND': 3, u'OK': 4}
    ordered = sorted(results, key=lambda r: (order.get(r['status'], 9), r['member'], r['layer']))
    bad = len([r for r in results if r['status'] != u'OK'])
    lines = [u'### Provided steel against the calculation', u'',
             u'{} of {} requirement(s) are not met.'.format(bad, len(results)), u'',
             u'| Member | Layer | Required mm2 | Provided mm2 | Provided / required | Status |', u'|---|---|---|---|---|---|']
    for r in ordered:
        ratio = u'{:.0%}'.format(r['provided'] / r['required']) if r['required'] > 0 else u'-'
        lines.append(u'| {} | {} | {:.0f} | {:.0f} | {} | {} |'.format(
            _md(r['member']), r['layer'], r['required'], r['provided'], ratio, r['status']))
    lines.extend([u'', u'Provided steel is the nominal area of the NOSA bars of each member and layer. AMBIGUOUS: '
                       u'several members carry that Mark; use the element id.'])
    return u'\n'.join(lines)


def provided_steel(doc, members):
    """
    {member: {layer name: as mm2}} for the member names (element ids or Marks) in the model: the nominal area of the
    NOSA bars of each host by their layer. None for a member that is not in the model, u'AMBIGUOUS' for a Mark that
    several reinforced members carry, {} for a member with no NOSA bars.
    """
    from Autodesk.Revit import DB
    from Autodesk.Revit.DB.Structure import RebarHostData
    from nosa_utils.revit_helpers import element_id_from_int
    hosts = reinforced_hosts(doc)
    by_mark = {}
    for hid, host in hosts.items():
        p = host.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
        mark = (p.AsString() or u'').strip() if p is not None else u''
        if mark:
            by_mark.setdefault(mark, []).append(hid)
    out = {}
    for member in members:
        host = None
        if member in by_mark:                               # a Mark wins over a number that happens to be an id
            if len(by_mark[member]) > 1:
                out[member] = u'AMBIGUOUS'
                continue
            host = hosts[by_mark[member][0]]
        else:
            try:
                value = int(member)
                host = hosts.get(value) or doc.GetElement(element_id_from_int(value))
            except (ValueError, TypeError):
                host = None
        if host is None:
            out[member] = None
            continue
        layers = {}
        data = RebarHostData.GetRebarHostData(host)
        for r in (data.GetRebarsInHost() if data is not None else []):
            layer = _text(r, u'NOSA_Rebar_Layer').lower()
            if not layer:
                continue
            try:
                n = int(r.Quantity)
            except Exception:  # nosa-lint: disable=NOSA006 - a bar without a quantity counts once
                n = 1
            try:
                size = doc.GetElement(r.GetTypeId()).BarNominalDiameter * 304.8        # exact, not rounded to mm
            except Exception:  # nosa-lint: disable=NOSA006 - falls back to the whole-mm helper
                size = _diameter_mm(doc, r)
            layers[layer] = layers.get(layer, 0.0) + bar_area_mm2(size, n)
        out[member] = layers
    return out


def parse_parameter_filter(text):
    """'Name = value' or 'Name != value' -> (name, negate, value); None when it is neither."""
    text = (text or u'').strip()
    i = text.find(u'=')
    if i < 1:
        return None
    negate = text[i - 1] == u'!'
    name = text[:i - 1 if negate else i].strip()
    if not name:
        return None
    return name, negate, text[i + 1:].strip()


def value_matches(actual, pattern):
    """Case-insensitive; a trailing * matches every value starting so; a lone * is any non-empty value."""
    a, w = (actual or u'').strip().lower(), (pattern or u'').strip().lower()
    if w == u'*':
        return bool(a)
    if w.endswith(u'*'):
        return a.startswith(w[:-1])
    return a == w


def parameter_text(element, name):
    """A parameter's value as the user reads it (text, or the formatted number); '' when absent or empty."""
    p = element.LookupParameter(name)
    if p is None or not p.HasValue:
        return u''
    try:
        return p.AsString() or p.AsValueString() or u''
    except Exception:  # nosa-lint: disable=NOSA006 - an unreadable value never matches
        return u''


def bars_with_parameter(rebars, name, negate, value):
    """The bars whose parameter `name` matches `value` (or does not, with negate)."""
    return [r for r in rebars if value_matches(parameter_text(r, name), value) != negate]


def tagged_ids(doc, view):
    """The ids of the elements a tag or a multi-rebar annotation of this view points at."""
    from Autodesk.Revit import DB
    from nosa_utils.revit_helpers import get_id_value
    tags = list(DB.FilteredElementCollector(doc, view.Id).OfClass(DB.IndependentTag))
    ids = set()
    for m in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.MultiReferenceAnnotation):
        try:
            ids.update(get_id_value(i) for i in m.GetElementsToDimension())
        except Exception:  # nosa-lint: disable=NOSA006 - falls back to the annotation's own tag
            pass
        tag = doc.GetElement(m.TagId)
        if isinstance(tag, DB.IndependentTag):
            tags.append(tag)
    for tag in tags:
        try:
            ids.update(get_id_value(i) for i in tag.GetTaggedLocalElementIds())
        except Exception:  # nosa-lint: disable=NOSA006 - a tag that cannot say what it tags tags nothing here
            continue
    return ids


def untagged_bars(doc, view):
    """The NOSA bars shown in the view that no tag or multi-rebar annotation of it points at."""
    from nosa_utils.revit_helpers import get_id_value
    tagged = tagged_ids(doc, view)
    return [r for r in model_rebars(doc, view)
            if _text(r, u'NOSA_Rebar_Layer') and get_id_value(r.Id) not in tagged]


def cage_name(label, taken):
    """A name for a cage that no assembly of the model carries yet: 'Cage B1', then 'Cage B1 (2)' ..."""
    base = u'Cage {}'.format(u''.join(c for c in u'{}'.format(label) if c not in u'\\:{}[]|;<>?~').strip())
    name, n = base, 2
    taken = set(t.lower() for t in taken)
    while name.lower() in taken:
        name = u'{} ({})'.format(base, n)
        n += 1
    return name


def _quantity(bar):
    try:
        return int(bar.Quantity)
    except Exception:  # nosa-lint: disable=NOSA006 - a bar without a quantity counts once
        return 1


def assemble_cages(doc, hosts):
    """
    One Revit assembly (a cage) per host, holding the host's NOSA bars that are in no assembly yet. Each host is its
    own SubTransaction, so one that Revit refuses leaves the others made. Run inside a transaction; the names are set
    afterwards with name_cages, because Revit gives an assembly its type only when this transaction commits.
    Returns {'made': [(host id, assembly id, name to give, bars)], 'skipped': [(host id, reason)]}.
    """
    import System
    from Autodesk.Revit import DB
    from Autodesk.Revit.DB import AssemblyInstance
    from Autodesk.Revit.DB.Structure import RebarHostData
    from nosa_utils.revit_helpers import get_id_value
    taken = set()
    for a in DB.FilteredElementCollector(doc).OfClass(AssemblyInstance):
        try:
            taken.add(a.AssemblyTypeName or u'')
        except Exception:  # nosa-lint: disable=NOSA006 - an assembly without a readable name only skips the clash check
            continue
    for t in DB.FilteredElementCollector(doc).OfClass(DB.AssemblyType):
        try:
            taken.add(t.Name or u'')
        except Exception:  # nosa-lint: disable=NOSA006 - a type whose name cannot be read only skips the clash check
            continue
    category = DB.ElementId(DB.BuiltInCategory.OST_Rebar)
    made, skipped = [], []
    for host in hosts:
        hid = get_id_value(host.Id)
        data = RebarHostData.GetRebarHostData(host)
        bars = [r for r in (data.GetRebarsInHost() if data is not None else [])
                if _text(r, u'NOSA_Rebar_Layer') and r.AssemblyInstanceId == DB.ElementId.InvalidElementId]
        if not bars:
            skipped.append((hid, u'no NOSA bars outside an assembly'))
            continue
        ids = System.Collections.Generic.List[DB.ElementId]([r.Id for r in bars])
        if not AssemblyInstance.AreElementsValidForAssembly(doc, ids, category):
            skipped.append((hid, u'Revit does not accept its bars in an assembly'))
            continue
        mark = host.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
        label = (mark.AsString() or u'').strip() if mark is not None else u''
        name = cage_name(label or hid, taken)
        sub = DB.SubTransaction(doc)
        sub.Start()
        try:
            assembly = AssemblyInstance.Create(doc, ids, category)
            sub.Commit()
        except Exception as e:  # nosa-lint: disable=NOSA006 - recorded as the reason, the other hosts go on
            if sub.HasStarted() and not sub.HasEnded():
                sub.RollBack()
            skipped.append((hid, u'{}'.format(e)))
            continue
        taken.add(name)
        made.append((hid, get_id_value(assembly.Id), name, sum(_quantity(r) for r in bars)))
    return {'made': made, 'skipped': skipped}


def name_cages(doc, made):
    """Gives the cages assemble_cages made their names, in a transaction of their own. Returns the names that failed."""
    from Autodesk.Revit.DB import AssemblyInstance
    from nosa_utils.revit_helpers import element_id_from_int
    failed = []
    for hid, aid, name, bars in made:
        try:
            assembly = doc.GetElement(element_id_from_int(aid))
            if not isinstance(assembly, AssemblyInstance):
                failed.append(name)                                # the cage is gone
                continue
            assembly.AssemblyTypeName = name
        except Exception:  # nosa-lint: disable=NOSA006 - the cage keeps Revit's own name
            failed.append(name)
    return failed


def history_text(issues):
    """The issue log of one drawing, newest first, for the window."""
    lines = []
    for issue in reversed(issues or []):
        lines.append(u'{} {} {} - {} mark(s){}'.format(
            issue.get('revision', u''), issue.get('status', u''), issue.get('date', u''),
            len(issue.get('bars') or {}), u': ' + u'; '.join(issue['changes']) if issue.get('changes') else u''))
    return u'\n'.join(lines) or u'Not issued yet.'


def same_member(a, b, tol_mm=2.0):
    """
    Two members are identical for copying their bars: the same type and the same size along their own axes.
    a, b: (type id, (length, width, height) mm in the member's own axes).
    """
    if a[0] != b[0]:
        return False
    return all(abs(x - y) <= tol_mm for x, y in zip(a[1], b[1]))


# ── In Revit (lazy imports) ─────────────────────────────────────────────

def _text(element, name):
    p = element.LookupParameter(name)
    return (p.AsString() or u'') if p is not None and p.HasValue else u''


def bar_mark(rebar):
    from Autodesk.Revit import DB
    mark = _text(rebar, u'NOSA_Rebar_Mark')
    if not mark:
        p = rebar.get_Parameter(DB.BuiltInParameter.REBAR_ELEM_SCHEDULE_MARK)
        mark = (p.AsString() or u'') if p is not None else u''
    return mark


def bar_location(rebar):
    """The location code on the bar's label (Comments), or the one its NOSA layer gives."""
    from Autodesk.Revit import DB
    p = rebar.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    code = (p.AsString() or u'') if p is not None else u''
    if code:
        return code
    import rebar_batch
    return rebar_batch.location_code(_text(rebar, u'NOSA_Rebar_Layer'))


def model_rebars(doc, view=None):
    from Autodesk.Revit import DB
    from Autodesk.Revit.DB.Structure import Rebar
    collector = DB.FilteredElementCollector(doc, view.Id) if view is not None else DB.FilteredElementCollector(doc)
    return [r for r in collector.OfClass(Rebar)]


def bars_in_group(rebars, key):
    return [r for r in rebars if key in layer_groups(_text(r, u'NOSA_Rebar_Layer'), bar_location(r))]


def bar_partition(rebar):
    from Autodesk.Revit import DB
    p = rebar.get_Parameter(DB.BuiltInParameter.NUMBER_PARTITION_PARAM)
    return (p.AsString() or u'') if p is not None else u''


def bars_in_partitions(rebars, wanted):
    return [r for r in rebars if partition_matches(bar_partition(r), wanted)]


def partitions_of(rebars):
    """The distinct partition names of these bars, in order."""
    return sorted(set(bar_partition(r) for r in rebars) - set([u'']), key=lambda n: (len(n), n))


def bars_with_marks(rebars, wanted):
    return [r for r in rebars if mark_matches(bar_mark(r), wanted)]


def _diameter_mm(doc, rebar):
    from Autodesk.Revit import DB
    try:
        bar_type = doc.GetElement(rebar.GetTypeId())
        return int(round(bar_type.BarNominalDiameter * 304.8))
    except Exception:
        p = rebar.get_Parameter(DB.BuiltInParameter.REBAR_BAR_DIAMETER)
        return int(round(p.AsDouble() * 304.8)) if p is not None else 0


def drawing_bars(doc, drawing):
    """The NOSA bars detailed on a drawing (NOSA_Rebar_Group)."""
    import bar_schedules
    return [r for r in model_rebars(doc) if _text(r, bar_schedules.DRAWING_PARAM) == drawing]


def drawings(doc):
    """Every drawing NOSA bars are detailed on, in sheet order."""
    import bar_schedules
    found = set(_text(r, bar_schedules.DRAWING_PARAM) for r in model_rebars(doc))
    found.discard(u'')
    return sorted(found, key=bar_schedules.natural_key)


def snapshot(doc, rebars):
    """{mark: [number of bars, size, cut length mm]} of a drawing's bars, as its schedule lists them."""
    import rebar_bending
    out = {}
    for r in rebars:
        mark = bar_mark(r) or u'?'
        try:
            n = int(r.Quantity)
        except Exception:
            n = 1
        try:
            length = float(rebar_bending.unit_cut_length_mm(r))
        except Exception:
            length = 0.0
        row = out.setdefault(mark, [0, _diameter_mm(doc, r), round(length)])
        row[0] += n
    return out


def _set_finalized(rebars, value):
    n = 0
    for r in rebars:
        p = r.LookupParameter(u'NOSA_Rebar_Finalized')
        if p is not None and not p.IsReadOnly:
            p.Set(1 if value else 0)
            n += 1
    return n


def _stamp_sheets(doc, drawing, revision, status):
    """The drawing's bar schedule sheets carry the issue's revision and status (SMDSC 4th ed. 4.5.1)."""
    from Autodesk.Revit import DB
    import bar_schedules
    n = 0
    for sheet in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        if _text(sheet, u'NOSA_BBS_Drawing') != drawing:
            continue
        ref, old = _text(sheet, u'NOSA_BBS_Ref'), _text(sheet, u'NOSA_BBS_Revision')
        key = ref[:-len(old) - 1] if old and ref.endswith(u'-' + old) else ref
        for name, value in ((u'NOSA_BBS_Revision', revision), (u'NOSA_BBS_Status', status),
                            (u'NOSA_BBS_Ref', bar_schedules.schedule_ref(key, revision))):
            p = sheet.LookupParameter(name)
            if p is not None and not p.IsReadOnly:
                p.Set(value)
        n += 1
    return n


def issue(doc, drawing, status, date, project):
    """
    T11.2 — issue a drawing: its bars are frozen (NOSA_Rebar_Finalized: renumbering and deleting leave them
    alone), its schedules take the next revision and the issue is logged with what changed since the last one.
    project: the rebar_project data, updated in place. In a transaction. Returns the issue.
    """
    bars = drawing_bars(doc, drawing)
    log = project.setdefault('issues', {}).setdefault(drawing, [])
    previous = log[-1] if log else None
    bars_now = snapshot(doc, bars)
    entry = {'revision': next_revision(previous['revision'] if previous else u''), 'status': status,
             'date': date, 'bars': bars_now,
             'changes': snapshot_changes(previous['bars'], bars_now) if previous else []}
    _set_finalized(bars, True)
    entry['sheets'] = _stamp_sheets(doc, drawing, entry['revision'], status)
    log.append(entry)
    return entry


def reopen(doc, drawing):
    """A drawing's bars unfrozen to be revised; the next issue logs what changed. In a transaction."""
    return _set_finalized(drawing_bars(doc, drawing), False)


def frozen_hosts(doc, hosts):
    """The hosts with issued (Finalized) bars: generating on them again would double their bars."""
    from Autodesk.Revit.DB.Structure import RebarHostData
    out = []
    for host in hosts:
        data = RebarHostData.GetRebarHostData(host)
        if data is None:
            continue
        for r in data.GetRebarsInHost():
            p = r.LookupParameter(u'NOSA_Rebar_Finalized')
            if p is not None and p.HasValue and p.AsInteger() == 1:
                out.append(host)
                break
    return out


# ── T11.3: copy a member's bars to the identical members ───────────────

def _frame(element):
    """The member's own axes as a Transform, or None for a member that is only ever moved (floors)."""
    from Autodesk.Revit import DB
    loc = getattr(element, 'Location', None)
    curve = getattr(loc, 'Curve', None) if loc is not None else None
    if isinstance(curve, DB.Line) and abs(curve.Direction.Z) < 0.999:
        t = DB.Transform.Identity
        x = curve.Direction.Normalize()
        t.Origin = curve.GetEndPoint(0)
        t.BasisX = x
        t.BasisY = DB.XYZ.BasisZ.CrossProduct(x).Normalize()
        t.BasisZ = x.CrossProduct(t.BasisY)
        return t
    if isinstance(element, DB.FamilyInstance):
        try:
            return element.GetTransform()
        except Exception:
            return None
    return None


def signature(element):
    """(type id, sizes mm along the member's own axes) for same_member."""
    from Autodesk.Revit import DB
    from nosa_utils.revit_helpers import get_id_value
    box = element.get_BoundingBox(None)
    if box is None:
        return None
    loc = getattr(element, 'Location', None)
    curve = getattr(loc, 'Curve', None) if loc is not None else None
    height = round((box.Max.Z - box.Min.Z) * 304.8)
    if curve is not None:
        sizes = (round(curve.Length * 304.8), height)
    elif isinstance(element, DB.FamilyInstance):
        sizes = (height,)
    else:
        sizes = (round((box.Max.X - box.Min.X) * 304.8), round((box.Max.Y - box.Min.Y) * 304.8), height)
    return get_id_value(element.GetTypeId()), sizes


def _transform(source, target):
    from Autodesk.Revit import DB
    a, b = _frame(source), _frame(target)
    if a is not None and b is not None:
        return b.Multiply(a.Inverse)
    sa, sb = source.get_BoundingBox(None), target.get_BoundingBox(None)
    return DB.Transform.CreateTranslation((sb.Min + sb.Max) * 0.5 - (sa.Min + sa.Max) * 0.5)


def identical_members(doc, source, candidates=None):
    """The members of the source's category and type with its size and no bars of their own."""
    from Autodesk.Revit import DB
    from Autodesk.Revit.DB.Structure import RebarHostData
    sig = signature(source)
    if sig is None:
        return []
    if candidates is None:
        candidates = DB.FilteredElementCollector(doc).OfCategoryId(source.Category.Id) \
            .WhereElementIsNotElementType().ToElements()
    out = []
    for el in candidates:
        if el.Id == source.Id:
            continue
        other = signature(el)
        if other is None or len(other[1]) != len(sig[1]) or not same_member(sig, other):
            continue
        data = RebarHostData.GetRebarHostData(el)
        if data is None or not data.IsValidHost() or data.GetRebarsInHost().Count:
            continue
        out.append(el)
    return out


def copy_bars(doc, source, targets):
    """
    The source's free bars copied onto each target with the transform from one member to the other, and
    hosted by it. In a transaction. Returns {'members': n, 'bars': n, 'errors': [text], 'targets': [the members copied]}.
    """
    from Autodesk.Revit import DB
    from Autodesk.Revit.DB.Structure import Rebar, RebarHostData
    from System.Collections.Generic import List
    data = RebarHostData.GetRebarHostData(source)
    bars = [r for r in data.GetRebarsInHost() if isinstance(r, Rebar)] if data is not None else []
    report = {'members': 0, 'bars': 0, 'errors': [], 'targets': []}
    if not bars:
        report['errors'].append(u'The source member has no bars to copy.')
        return report
    ids = List[DB.ElementId]([r.Id for r in bars])
    options = DB.CopyPasteOptions()
    for target in targets:
        sub = DB.SubTransaction(doc)
        sub.Start()
        try:
            new = DB.ElementTransformUtils.CopyElements(doc, ids, doc, _transform(source, target), options)
            copied = 0
            for eid in new:
                bar = doc.GetElement(eid)
                if not isinstance(bar, Rebar):
                    continue
                if bar.GetHostId() != target.Id:
                    bar.SetHostId(doc, target.Id)
                p = bar.LookupParameter(u'NOSA_Rebar_Finalized')
                if p is not None and not p.IsReadOnly:
                    p.Set(0)
                copied += 1
            sub.Commit()
            report['members'] += 1
            report['bars'] += copied
            report['targets'].append(target)
        except Exception as e:
            if sub.HasStarted():
                sub.RollBack()                  # a member half copied leaves no stray bars
            report['errors'].append(u'{}: {}'.format(target.Id, e))
    return report
