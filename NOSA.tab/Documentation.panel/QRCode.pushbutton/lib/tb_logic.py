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
_VECTOR_PREFIX = u'NOSA_QR_'  # FilledRegion types of the earlier vector QR codes
# "QR" at the start of a word: matches "NOSA Img QR", "qrchimp" and "NosaQR", not "SQR".
_QR_WORD = re.compile(u'(?<![A-Za-z])[Qq][Rr]|(?<![A-Z])QR')
_NOT_FOUND = u'No QR image found (an image or a nested family with "QR" in its name)'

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

def _update_family(doc, family, png_path):
    """Return ('ok' | 'skip' | 'error', message)."""
    name = element_name(family)
    open_docs = []
    step = u'open the family'
    try:
        if not family.IsEditable:
            return 'skip', u'The family cannot be edited'
        family_doc = doc.EditFamily(family)
        open_docs.append(family_doc)
        replaced = []

        step = u'replace the QR image'
        direct = _qr_images(family_doc)
        if direct:
            _reload_images(family_doc, direct, png_path)
            replaced.extend(element_name(image_type) for image_type, _images in direct)

        for nested in _nested_qr_families(family_doc):
            nested_name = element_name(nested)
            step = u'open the nested family "{}"'.format(nested_name)
            nested_doc = family_doc.EditFamily(nested)
            open_docs.append(nested_doc)
            groups = _qr_images(nested_doc, dedicated=True)
            if groups:
                step = u'replace the image in "{}"'.format(nested_name)
                _reload_images(nested_doc, groups, png_path)
                step = u'load "{}" into the titleblock'.format(nested_name)
                _load_back(nested_doc, family_doc, nested_name)
                _forget(open_docs, nested_doc)
                replaced.append(nested_name)

        if not replaced:
            step = u'replace the vector QR code'
            regions = _vector_qr_regions(family_doc)
            if regions and _replace_vector_qr(family_doc, regions, png_path):
                replaced.append(u'vector QR code')

        if not replaced:
            return 'skip', _NOT_FOUND

        step = u'load the titleblock into the project'
        _load_back(family_doc, doc, name)
        _forget(open_docs, family_doc)
        return 'ok', u'QR replaced: {}'.format(u', '.join(replaced))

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

def run(doc, png_path, progress=None):
    """
    Replace the QR code in every titleblock family of the project.
    progress(done, total, family_name) is called before each family.
    Returns a list of (family_name, status, message), status 'ok' | 'skip' | 'error'.
    """
    families = _titleblock_families(doc)
    if not families:
        return [(u'(none)', 'error', u'No titleblock families are loaded in this project.')]
    results = []
    for index, family in enumerate(families):
        name = element_name(family) or u'(unnamed)'
        if progress:
            progress(index, len(families), name)
        status, message = _update_family(doc, family, png_path)
        results.append((name, status, message))
    return results
