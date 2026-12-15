# -*- coding: utf-8 -*-
"""
tb_logic.py  v12
Replace the QR code image of every titleblock family in the project.

The QR image is recognised by name only: an image whose type name contains "QR", placed
in the titleblock family, or the image of a nested family whose name contains "QR".
Logos and other images are never touched.
"""

import os
import re
import tempfile
import traceback

from Autodesk.Revit import DB
from nosa_utils import transactions as nosa_tx  # T8.1: no Revit failure dialogs
from nosa_utils import unit_conversion
from nosa_utils.revit_helpers import element_name, get_id_value
from nosa_utils.telemetry import log_error, log_swallowed

_LOG = u'qrcode'
_QR_SIZE_FT = 24.0 * unit_conversion.MM_TO_FT
_VECTOR_PREFIX = u'NOSA_QR_'  # FilledRegion types of the vector QR codes
_BLACK_TYPE = u'NOSA_QR_Black'
_ORANGE_TYPE = u'NOSA_QR_Orange'
_MM = unit_conversion.MM_TO_FT
# "QR" at the start of a word: matches "NOSA Img QR", "qrchimp" and "NosaQR", not "SQR".
_QR_WORD = re.compile(u'(?<![A-Za-z])[Qq][Rr]|(?<![A-Z])QR')
_NOT_FOUND = u'No QR code found (an image, a vector code or a nested family with "QR" in its name)'

_LOAD_OPTIONS_CLASS = []


def is_qr_name(name):
    return bool(_QR_WORD.search(name or u''))


def _load_options():
    """IFamilyLoadOptions that overwrites the loaded family (built on first use)."""
    if not _LOAD_OPTIONS_CLASS:
        class _LoadOptions(DB.IFamilyLoadOptions):
            def OnFamilyFound(self, familyInUse, overwriteParameterValues):
                try:
                    overwriteParameterValues.Value = True
                except (AttributeError, TypeError):
                    log_swallowed(_LOG, u'OnFamilyFound')
                return True

            def OnSharedFamilyFound(self, sharedFamily, familyInUse,
                                    source, overwriteParameterValues):
                try:
                    source.Value = DB.FamilySource.Family
                    overwriteParameterValues.Value = True
                except (AttributeError, TypeError):
                    log_swallowed(_LOG, u'OnSharedFamilyFound')
                return True
        _LOAD_OPTIONS_CLASS.append(_LoadOptions)
    return _LOAD_OPTIONS_CLASS[0]()


def _elements(doc, element_class):
    return list(DB.FilteredElementCollector(doc).OfClass(element_class).ToElements())


def _change(doc, name, action):
    """Run action() in a transaction; raise when Revit does not accept the change."""
    with nosa_tx.guard(DB.Transaction(doc, name)) as t:
        t.Start()
        action()
        status = t.Commit()
    if status != DB.TransactionStatus.Committed:
        raise RuntimeError(u'Revit did not accept the change "{}".'.format(name))


def _close(family_doc):
    try:
        family_doc.Close(False)
    except Exception:
        log_swallowed(_LOG, u'_close')


def _open_family_titles(app):
    """Lower-case names (no .rfa) of the families open in the Family Editor."""
    titles = set()
    try:
        for open_doc in app.Documents:
            if open_doc.IsFamilyDocument:
                title = (open_doc.Title or u'').strip()
                if title.lower().endswith(u'.rfa'):
                    title = title[:-4]
                titles.add(title.lower())
    except Exception:
        log_swallowed(_LOG, u'_open_family_titles')
    return titles


def _refuse_if_open(open_titles, family_name):
    """EditFamily hands back a family already open in the editor, and closing it would lose its changes."""
    if (family_name or u'').strip().lower() in open_titles:
        raise FamilyOpenError(u'"{}" is open in the Family Editor. Save and close it, then run again.'
                              .format(family_name))


class FamilyOpenError(RuntimeError):
    pass


def _open_family_docs(app):
    """The family documents open now; raises FamilyOpenError when they cannot be listed."""
    try:
        return [open_doc for open_doc in app.Documents if open_doc.IsFamilyDocument]
    except Exception:
        log_swallowed(_LOG, u'_open_family_docs')
        raise FamilyOpenError(u'Revit did not list its open documents, so no family was edited.')


def _edit_family(owner_doc, family, app):
    """EditFamily that refuses a family already open in the editor (closing it would lose its changes)."""
    already_open = _open_family_docs(app)
    family_doc = owner_doc.EditFamily(family)
    if any(family_doc.Equals(open_doc) for open_doc in already_open):
        raise FamilyOpenError(u'"{}" is open in the Family Editor. Save and close it, then run again.'
                              .format(element_name(family)))
    return family_doc


def _forget(open_docs, closed_doc):
    """Drop a closed document by identity: list.remove compares it, which Revit refuses."""
    open_docs[:] = [item for item in open_docs if item is not closed_doc]


# ---------------------------------------------------------------------------
# Finding the QR code
# ---------------------------------------------------------------------------

def _titleblock_families(doc):
    families = {}
    elements = (DB.FilteredElementCollector(doc)
                .OfCategory(DB.BuiltInCategory.OST_TitleBlocks)
                .ToElements())
    for element in elements:
        try:
            symbol = element if hasattr(element, 'Family') else doc.GetElement(element.GetTypeId())
            family = symbol.Family
            families[get_id_value(family.Id)] = family
        except Exception:
            log_swallowed(_LOG, u'_titleblock_families')
    return sorted(families.values(), key=element_name)


def _qr_images(family_doc, dedicated=False):
    """
    [(ImageType, [ImageInstance])] for the QR images placed in family_doc.

    In a dedicated QR family a single image counts even when its name says nothing.
    """
    placed = {}
    for image in _elements(family_doc, DB.ImageInstance):
        image_type = family_doc.GetElement(image.GetTypeId())
        key = get_id_value(image_type.Id)
        placed.setdefault(key, (image_type, []))[1].append(image)
    named = [group for group in placed.values() if is_qr_name(element_name(group[0]))]
    if named:
        return named
    if dedicated and len(placed) == 1:
        return list(placed.values())
    return []


def _nested_qr_families(family_doc):
    """Nested families named "QR" that have at least one instance placed."""
    families = {}
    for instance in _elements(family_doc, DB.FamilyInstance):
        family = family_doc.GetElement(instance.GetTypeId()).Family
        if is_qr_name(element_name(family)):
            families[get_id_value(family.Id)] = family
    return sorted(families.values(), key=element_name)


def _vector_qr_regions(family_doc):
    type_ids = [region_type.Id for region_type in _elements(family_doc, DB.FilledRegionType)
                if element_name(region_type).startswith(_VECTOR_PREFIX)]
    if not type_ids:
        return []
    return [region for region in _elements(family_doc, DB.FilledRegion)
            if region.GetTypeId() in type_ids]


# ---------------------------------------------------------------------------
# Replacing it
# ---------------------------------------------------------------------------

def _image_options(png_path):
    return DB.ImageTypeOptions(png_path, False, DB.ImageTypeSource.Import)


def _restore(image, side, centre):
    """Give a reloaded QR image its previous size (kept square) and position."""
    pinned = image.Pinned
    if pinned:
        image.Pinned = False
    locked = image.LockProportions
    image.LockProportions = False
    image.Width = side
    image.Height = side
    image.LockProportions = locked
    image.SetLocation(centre, DB.BoxPlacement.Center)
    if pinned:
        image.Pinned = True


def _reload_images(family_doc, groups, png_path):
    """Reload the image types in place, so position and draw order are kept."""
    def action():
        for image_type, images in groups:
            before = [(image, min(image.Width, image.Height),
                       image.GetLocation(DB.BoxPlacement.Center)) for image in images]
            image_type.ReloadFrom(_image_options(png_path))
            family_doc.Regenerate()
            for image, side, centre in before:
                _restore(image, side, centre)
    _change(family_doc, u'NOSA - Replace QR image', action)


def _replace_vector_qr(family_doc, regions, png_path):
    """Swap an earlier vector QR code for a 24 mm image at the same centre."""
    for view in _elements(family_doc, DB.View):
        boxes = [box for box in (region.get_BoundingBox(view) for region in regions
                                 if region.OwnerViewId == view.Id) if box is not None]
        if boxes:
            break
    else:
        return False
    centre = DB.XYZ((min(b.Min.X for b in boxes) + max(b.Max.X for b in boxes)) / 2.0,
                    (min(b.Min.Y for b in boxes) + max(b.Max.Y for b in boxes)) / 2.0, 0)

    def action():
        for region in regions:
            family_doc.Delete(region.Id)
        image_type = DB.ImageType.Create(family_doc, _image_options(png_path))
        placement = DB.ImagePlacementOptions(centre, DB.BoxPlacement.Center)
        image = DB.ImageInstance.Create(family_doc, view, image_type.Id, placement)
        _restore(image, _QR_SIZE_FT, centre)
    _change(family_doc, u'NOSA - Replace QR image', action)
    return True


# ---------------------------------------------------------------------------
# Drawing the QR code as filled regions
# ---------------------------------------------------------------------------

def _solid_fill_id(family_doc):
    for element in _elements(family_doc, DB.FillPatternElement):
        pattern = element.GetFillPattern()
        if pattern.IsSolidFill and pattern.Target == DB.FillPatternTarget.Drafting:
            return element.Id
    return None


def _region_type(family_doc, name, rgb):
    """The solid FilledRegionType called `name`, created from another region type when missing."""
    types = {}
    for region_type in _elements(family_doc, DB.FilledRegionType):
        types.setdefault(element_name(region_type), region_type)
    if name in types:
        return types[name]
    base = next((t for n, t in sorted(types.items()) if not n.startswith(_VECTOR_PREFIX)), None) \
        or next(iter(types.values()), None)
    if base is None:
        raise RuntimeError(u'The family has no filled region type to build the QR code from.')
    created = base.Duplicate(name)
    solid = _solid_fill_id(family_doc)
    if solid is None:
        raise RuntimeError(u'The family has no solid fill pattern for the QR code.')
    created.ForegroundPatternId = solid
    created.ForegroundPatternColor = DB.Color(*rgb)
    return created


_INVISIBLE_NAMES = (u'<invisible lines>', u'invisible lines')


def _is_invisible_style(style):
    category = getattr(style, 'GraphicsStyleCategory', None)
    if category is None:
        return False
    try:
        if get_id_value(category.Id) == int(DB.BuiltInCategory.OST_InvisibleLines):
            return True
    except Exception:
        log_swallowed(_LOG, u'_is_invisible_style')
    return (element_name(category) or u'').strip().lower() in _INVISIBLE_NAMES


def _invisible_lines_id(family_doc):
    """The <Invisible lines> style for filled region edges, so a region exports as a bare hatch."""
    try:
        for style_id in DB.FilledRegion.GetValidLineStyleIdsForFilledRegion(family_doc):
            if _is_invisible_style(family_doc.GetElement(style_id)):
                return style_id
    except Exception:
        log_swallowed(_LOG, u'_invisible_lines_id')
    return None


def _circle_loop(cx, cy, radius):
    """Closed loop of two half circles, centre and radius in feet."""
    top, bottom = DB.XYZ(cx, cy + radius, 0), DB.XYZ(cx, cy - radius, 0)
    left, right = DB.XYZ(cx - radius, cy, 0), DB.XYZ(cx + radius, cy, 0)
    loop = DB.CurveLoop()
    loop.Append(DB.Arc.Create(left, right, top))
    loop.Append(DB.Arc.Create(right, left, bottom))
    return loop


def _polygon_loop(points, arcs=None):
    """Closed loop through `points`; edge i is an arc through arcs[i] when given."""
    arcs = arcs or {}
    loop = DB.CurveLoop()
    for index, start in enumerate(points):
        end = points[(index + 1) % len(points)]
        if index in arcs:
            loop.Append(DB.Arc.Create(start, end, arcs[index]))
        else:
            loop.Append(DB.Line.CreateBound(start, end))
    return loop


def _build_vector_qr(family_doc, view, centre, geometry):
    """Create the filled regions of a qr_vector geometry around `centre` (feet); call inside a transaction."""
    from System.Collections.Generic import List
    black = _region_type(family_doc, _BLACK_TYPE, (0x22, 0x22, 0x22))
    orange = _region_type(family_doc, _ORANGE_TYPE, (255, 95, 0))
    invisible = _invisible_lines_id(family_doc)
    if invisible is None:
        raise RuntimeError(u'The family has no <Invisible lines> style for the QR code edges.')

    def place(region_type, loops):
        region = DB.FilledRegion.Create(family_doc, region_type.Id, view.Id, List[DB.CurveLoop](loops))
        region.SetLineStyleId(invisible)

    def at(x, y):
        return centre.X + x * _MM, centre.Y + y * _MM

    for x, y, radius in geometry['dots'] + geometry['eyes']:
        cx, cy = at(x, y)
        place(black, [_circle_loop(cx, cy, radius * _MM)])
    for x, y, outer, inner in geometry['rings']:
        cx, cy = at(x, y)
        place(orange, [_circle_loop(cx, cy, outer * _MM), _circle_loop(cx, cy, inner * _MM)])
    if geometry['logo']:
        def xyz(x, y):
            return DB.XYZ(centre.X + x * _MM, centre.Y + y * _MM, 0)
        arcs = dict((i, xyz(x, y)) for i, (x, y) in (geometry.get('logo_arcs') or {}).items())
        place(orange, [_polygon_loop([xyz(x, y) for x, y in geometry['logo']], arcs)])


def _slot_of(family_doc, element):
    """(view, centre, side in mm) of an image or region."""
    view = family_doc.GetElement(element.OwnerViewId)
    box = element.get_BoundingBox(view) if view is not None else None
    if box is None:
        raise RuntimeError(u'The QR code is not in a view where its size can be read.')
    centre = DB.XYZ((box.Min.X + box.Max.X) / 2.0, (box.Min.Y + box.Max.Y) / 2.0, 0)
    return view, centre, min(box.Max.X - box.Min.X, box.Max.Y - box.Min.Y) / _MM


def _check_slot(side_mm, geometry):
    if side_mm < geometry['size_mm'] * 0.9:
        raise RuntimeError(u'The QR slot is {:.0f} mm, smaller than the {:g} mm vector code.'
                           .format(side_mm, geometry['size_mm']))


def _vector_from_images(family_doc, groups, geometry):
    """Swap the QR images for the vector code, centred where each image was."""
    slots = []
    for _image_type, images in groups:
        for image in images:
            slots.append((image,) + _slot_of(family_doc, image))
    for _image, _view, _centre, side in slots:
        _check_slot(side, geometry)

    def action():
        for image, view, centre, _side in slots:
            _build_vector_qr(family_doc, view, centre, geometry)
            family_doc.Delete(image.Id)
        for image_type, _images in groups:
            try:
                family_doc.Delete(image_type.Id)
            except Exception:
                log_swallowed(_LOG, u'_vector_from_images')
    _change(family_doc, u'NOSA - Replace QR image', action)


def _vector_from_regions(family_doc, regions, geometry):
    """Rebuild an earlier vector QR code at the same place."""
    view, centre, side = _slot_of_regions(family_doc, regions)
    _check_slot(side, geometry)

    def action():
        for region in regions:
            family_doc.Delete(region.Id)
        _build_vector_qr(family_doc, view, centre, geometry)
    _change(family_doc, u'NOSA - Replace QR image', action)


def _slot_of_regions(family_doc, regions):
    view = family_doc.GetElement(regions[0].OwnerViewId)
    boxes = [box for box in (region.get_BoundingBox(view) for region in regions) if box is not None] \
        if view is not None else []
    if not boxes:
        raise RuntimeError(u'The QR code is not in a view where its size can be read.')
    centre = DB.XYZ((min(b.Min.X for b in boxes) + max(b.Max.X for b in boxes)) / 2.0,
                    (min(b.Min.Y for b in boxes) + max(b.Max.Y for b in boxes)) / 2.0, 0)
    side = min(max(b.Max.X for b in boxes) - min(b.Min.X for b in boxes),
               max(b.Max.Y for b in boxes) - min(b.Min.Y for b in boxes)) / _MM
    return view, centre, side


# ---------------------------------------------------------------------------
# Loading the edited families back
# ---------------------------------------------------------------------------

def _load_back(family_doc, target_doc, family_name):
    """
    Load an edited family into target_doc under its own name, and close it.

    If Revit refuses the direct load, the family goes through a temporary file that has
    exactly the family name, so it replaces the original instead of adding a copy.
    """
    try:
        family_doc.LoadFamily(target_doc, _load_options())
    except Exception as direct_error:
        log_swallowed(_LOG, u'_load_back')
        folder = tempfile.mkdtemp(prefix='nosa_qr_')
        path = os.path.join(folder, family_name + u'.rfa')
        try:
            family_doc.SaveAs(path, DB.SaveAsOptions())
            family_doc.Close(False)

            def action():
                result = target_doc.LoadFamily(path, _load_options())
                loaded = result[0] if isinstance(result, (list, tuple)) else result
                if not loaded:
                    raise RuntimeError(u'Revit could not load the family "{}" ({}).'
                                       .format(family_name, direct_error))
            _change(target_doc, u'NOSA - Reload family', action)
        finally:
            _delete_temporary(folder)
        return
    _close(family_doc)


def _delete_temporary(folder):
    try:
        for name in os.listdir(folder):
            os.remove(os.path.join(folder, name))
        os.rmdir(folder)
    except OSError:
        log_swallowed(_LOG, u'_delete_temporary')


# ---------------------------------------------------------------------------
# Per titleblock family
# ---------------------------------------------------------------------------

def _update_family(doc, family, png_path, vector=None, open_titles=None):
    """Return ('ok' | 'skip' | 'error', message). `vector` is a qr_vector geometry, or None for the image."""
    name = element_name(family)
    if open_titles is None:
        open_titles = _open_family_titles(doc.Application)
    open_docs = []
    step = u'open the family'
    try:
        if not family.IsEditable:
            return 'skip', u'The family cannot be edited'
        _refuse_if_open(open_titles, name)
        family_doc = _edit_family(doc, family, doc.Application)
        open_docs.append(family_doc)
        replaced = []

        step = u'replace the QR image'
        direct = _qr_images(family_doc)
        if direct:
            if vector:
                names = [element_name(image_type) for image_type, _images in direct]  # deleted below
                _vector_from_images(family_doc, direct, vector)
            else:
                _reload_images(family_doc, direct, png_path)
                names = [element_name(image_type) for image_type, _images in direct]  # the new image's name
            replaced.extend(names)

        for nested in _nested_qr_families(family_doc):
            nested_name = element_name(nested)
            step = u'open the nested family "{}"'.format(nested_name)
            _refuse_if_open(open_titles, nested_name)
            nested_doc = _edit_family(family_doc, nested, doc.Application)
            open_docs.append(nested_doc)
            groups = _qr_images(nested_doc, dedicated=True)
            nested_regions = [] if groups else _vector_qr_regions(nested_doc)
            if groups or nested_regions:
                step = u'replace the QR code in "{}"'.format(nested_name)
                if groups and vector:
                    _vector_from_images(nested_doc, groups, vector)
                elif groups:
                    _reload_images(nested_doc, groups, png_path)
                elif vector:
                    _vector_from_regions(nested_doc, nested_regions, vector)
                else:
                    _replace_vector_qr(nested_doc, nested_regions, png_path)
                step = u'load "{}" into the titleblock'.format(nested_name)
                _load_back(nested_doc, family_doc, nested_name)
                _forget(open_docs, nested_doc)
                replaced.append(nested_name)

        step = u'replace the vector QR code'
        regions = _vector_qr_regions(family_doc)
        if regions and vector:
            _vector_from_regions(family_doc, regions, vector)
            replaced.append(u'vector QR code')
        elif regions and _replace_vector_qr(family_doc, regions, png_path):
            replaced.append(u'vector QR code')

        if not replaced:
            return 'skip', _NOT_FOUND

        step = u'load the titleblock into the project'
        _load_back(family_doc, doc, name)
        _forget(open_docs, family_doc)
        return 'ok', u'QR replaced: {}'.format(u', '.join(replaced))

    except FamilyOpenError as error:
        return 'skip', u'{}'.format(error)

    except Exception as error:
        log_error(u'QRCode/PlaceTitleblocks',
                  u'{}: could not {}: {}'.format(name, step, error),
                  traceback.format_exc(), doc.Application.VersionNumber)
        return 'error', u'Could not {}: {}'.format(step, error)

    finally:
        for family_doc in reversed(open_docs):
            _close(family_doc)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def run(doc, png_path, progress=None, vector=None):
    """
    Replace the QR code in every titleblock family of the project (by the vector code when `vector` is given).
    progress(done, total, family_name) is called before each family.
    Returns a list of (family_name, status, message), status 'ok' | 'skip' | 'error'.
    """
    families = _titleblock_families(doc)
    if not families:
        return [(u'(none)', 'error', u'No titleblock families are loaded in this project.')]
    open_titles = _open_family_titles(doc.Application)
    results = []
    for index, family in enumerate(families):
        name = element_name(family) or u'(unnamed)'
        if progress:
            progress(index, len(families), name)
        status, message = _update_family(doc, family, png_path, vector, open_titles)
        results.append((name, status, message))
    return results
