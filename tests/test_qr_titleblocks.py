# -*- coding: utf-8 -*-
"""QRCode titleblock update: which images and families count as the QR code."""
import os
import sys
import types

import pytest

_EXT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
_LIB = os.path.join(_EXT, 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from tests_support import revit_stubs  # noqa: E402

_TB_LOGIC = os.path.join(
    _EXT, 'NOSA.tab', 'Documentation.panel', 'QRCode.pushbutton', 'lib', 'tb_logic.py')

# permissive_imports puts the stubs of the other test files back on exit
with revit_stubs.permissive_imports():
    tb = revit_stubs.load_module('qr_tb_logic_under_test', _TB_LOGIC)


@pytest.mark.parametrize('name', [
    u'NOSA_QR.png', u'QR.png', u'qrchimpX1024.png', u'NOSA Img QR', u'NOSA Titleblock A1 QR',
    u'NosaQR.png', u'qr-code.jpg',
])
def test_names_that_mark_a_qr_code(name):
    assert tb.is_qr_name(name)


@pytest.mark.parametrize('name', [
    u'nosa orange grey.png', u'nosa.pdf', u'NOSA Img A4 Header', u'NOSA Img Teams background',
    u'Anno_Symbol_NOSA_logo', u'SQR.png', u'sqr_logo.png', u'', None,
])
def test_logos_and_other_images_are_never_a_qr_code(name):
    assert not tb.is_qr_name(name)


class _Document(object):
    """A family document with images placed as (type id, type name) pairs."""

    def __init__(self, placed):
        self.types = {key: types.SimpleNamespace(Id=_id(key), Name=name)
                      for key, name in placed}
        self.images = [types.SimpleNamespace(GetTypeId=lambda key=key: _id(key))
                       for key, _name in placed]

    def GetElement(self, element_id):
        return self.types[element_id.Value]


def _id(value):
    return types.SimpleNamespace(Value=value)


def _found(placed, monkeypatch, dedicated=False):
    document = _Document(placed)
    monkeypatch.setattr(tb, '_elements', lambda doc, _class: doc.images)
    return sorted(image_type.Name for image_type, _images in tb._qr_images(document, dedicated))


def test_only_the_image_named_qr_is_chosen(monkeypatch):
    placed = [(1, u'nosa orange grey.png'), (2, u'qrchimpX1024.png'), (3, u'nosa.pdf')]
    assert _found(placed, monkeypatch) == [u'qrchimpX1024.png']


def test_a_titleblock_with_a_single_unnamed_image_is_left_alone(monkeypatch):
    assert _found([(1, u'nosa orange grey.png')], monkeypatch) == []


def test_a_dedicated_qr_family_may_hold_one_unnamed_image(monkeypatch):
    assert _found([(1, u'download.png')], monkeypatch, dedicated=True) == [u'download.png']


def test_a_dedicated_qr_family_with_several_unnamed_images_is_left_alone(monkeypatch):
    placed = [(1, u'download.png'), (2, u'logo.png')]
    assert _found(placed, monkeypatch, dedicated=True) == []


class _OpenFamily(object):
    """Like a Revit family document: once it is closed, even comparing it raises."""

    __hash__ = object.__hash__

    def __init__(self, nested=None):
        self.closed = False
        self.nested = nested

    def __eq__(self, other):
        if self.closed or getattr(other, 'closed', False):
            raise RuntimeError(u'The referenced object is not valid')
        return self is other

    def __ne__(self, other):
        return not self.__eq__(other)

    def EditFamily(self, _family):
        return self.nested


def test_a_nested_qr_family_is_loaded_back_and_then_the_titleblock(monkeypatch):
    nested = _OpenFamily()
    titleblock = _OpenFamily(nested)
    project = types.SimpleNamespace(EditFamily=lambda _family: titleblock)
    loaded, closed = [], []

    def _load_back(source, _target, name):
        loaded.append(name)
        source.closed = True

    def _images(document, dedicated=False):
        return [(types.SimpleNamespace(Name=u'QR.png'), [])] if document is nested else []

    monkeypatch.setattr(tb, 'element_name', lambda item: item.Name)
    monkeypatch.setattr(tb, '_qr_images', _images)
    monkeypatch.setattr(tb, '_nested_qr_families',
                        lambda _document: [types.SimpleNamespace(Name=u'NOSA Img QR')])
    monkeypatch.setattr(tb, '_reload_images', lambda *_args: None)
    monkeypatch.setattr(tb, '_load_back', _load_back)
    monkeypatch.setattr(tb, '_close', closed.append)
    monkeypatch.setattr(tb, 'log_error', lambda *_args: None)
    project.Application = types.SimpleNamespace(VersionNumber=u'2027')

    family = types.SimpleNamespace(IsEditable=True, Name=u'NOSA Titleblock')
    assert tb._update_family(project, family, u'x.png') == (
        'ok', u'QR replaced: NOSA Img QR')
    assert loaded == [u'NOSA Img QR', u'NOSA Titleblock'] and not closed


def test_every_copy_of_the_qr_image_is_grouped_with_its_type(monkeypatch):
    document = _Document([(2, u'QR.png'), (2, u'QR.png')])
    monkeypatch.setattr(tb, '_elements', lambda doc, _class: doc.images)
    ((image_type, images),) = tb._qr_images(document)
    assert image_type.Name == u'QR.png' and len(images) == 2
