# -*- coding: utf-8 -*-
"""QRCode titleblock update: which images and families count as the QR code."""
import os
import sys
import types
import unittest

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

_QR_NAMES = [
    u'NOSA_QR.png', u'QR.png', u'qrchimpX1024.png', u'NOSA Img QR', u'NOSA Titleblock A1 QR',
    u'NosaQR.png', u'qr-code.jpg',
]

_NOT_QR_NAMES = [
    u'nosa orange grey.png', u'nosa.pdf', u'NOSA Img A4 Header', u'NOSA Img Teams background',
    u'Anno_Symbol_NOSA_logo', u'SQR.png', u'sqr_logo.png', u'', None,
]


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

    def Equals(self, other):
        return self.__eq__(other)


class QRTitleblocksTest(unittest.TestCase):

    def _patch(self, obj, name, value):
        self.addCleanup(setattr, obj, name, getattr(obj, name))
        setattr(obj, name, value)

    def _found(self, placed, dedicated=False):
        document = _Document(placed)
        self._patch(tb, '_elements', lambda doc, _class: doc.images)
        return sorted(image_type.Name for image_type, _images in tb._qr_images(document, dedicated))

    def test_names_that_mark_a_qr_code(self):
        for name in _QR_NAMES:
            with self.subTest(name=name):
                self.assertTrue(tb.is_qr_name(name))

    def test_logos_and_other_images_are_never_a_qr_code(self):
        for name in _NOT_QR_NAMES:
            with self.subTest(name=name):
                self.assertFalse(tb.is_qr_name(name))

    def test_only_the_image_named_qr_is_chosen(self):
        placed = [(1, u'nosa orange grey.png'), (2, u'qrchimpX1024.png'), (3, u'nosa.pdf')]
        self.assertEqual(self._found(placed), [u'qrchimpX1024.png'])

    def test_a_titleblock_with_a_single_unnamed_image_is_left_alone(self):
        self.assertEqual(self._found([(1, u'nosa orange grey.png')]), [])

    def test_a_dedicated_qr_family_may_hold_one_unnamed_image(self):
        self.assertEqual(self._found([(1, u'download.png')], dedicated=True), [u'download.png'])

    def test_a_dedicated_qr_family_with_several_unnamed_images_is_left_alone(self):
        placed = [(1, u'download.png'), (2, u'logo.png')]
        self.assertEqual(self._found(placed, dedicated=True), [])

    def test_a_nested_qr_family_is_loaded_back_and_then_the_titleblock(self):
        nested = _OpenFamily()
        titleblock = _OpenFamily(nested)
        project = types.SimpleNamespace(EditFamily=lambda _family: titleblock)
        loaded, closed = [], []

        def _load_back(source, _target, name):
            loaded.append(name)
            source.closed = True

        def _images(document, dedicated=False):
            return [(types.SimpleNamespace(Name=u'QR.png'), [])] if document is nested else []

        self._patch(tb, 'element_name', lambda item: item.Name)
        self._patch(tb, '_qr_images', _images)
        self._patch(tb, '_nested_qr_families',
                    lambda _document: [types.SimpleNamespace(Name=u'NOSA Img QR')])
        self._patch(tb, '_reload_images', lambda *_args: None)
        self._patch(tb, '_load_back', _load_back)
        self._patch(tb, '_close', closed.append)
        self._patch(tb, 'log_error', lambda *_args: None)
        project.Application = types.SimpleNamespace(VersionNumber=u'2027', Documents=[])

        family = types.SimpleNamespace(IsEditable=True, Name=u'NOSA Titleblock')
        self.assertEqual(tb._update_family(project, family, u'x.png'), (
            'ok', u'QR replaced: NOSA Img QR'))
        self.assertEqual(loaded, [u'NOSA Img QR', u'NOSA Titleblock'])
        self.assertFalse(closed)

    def test_every_copy_of_the_qr_image_is_grouped_with_its_type(self):
        document = _Document([(2, u'QR.png'), (2, u'QR.png')])
        self._patch(tb, '_elements', lambda doc, _class: doc.images)
        ((image_type, images),) = tb._qr_images(document)
        self.assertEqual(image_type.Name, u'QR.png')
        self.assertEqual(len(images), 2)


    def _styles_document(self, names):
        styles = {index: types.SimpleNamespace(GraphicsStyleCategory=types.SimpleNamespace(
            Id=_id(-1 - index), Name=name)) for index, name in enumerate(names)}
        fake_db = types.SimpleNamespace(
            FilledRegion=types.SimpleNamespace(
                GetValidLineStyleIdsForFilledRegion=lambda _doc: [_id(i) for i in styles]),
            BuiltInCategory=types.SimpleNamespace(OST_InvisibleLines=-2000064))
        self._patch(tb, 'DB', fake_db)
        self._patch(tb, 'get_id_value', lambda eid: eid.Value)
        return types.SimpleNamespace(GetElement=lambda eid: styles[eid.Value])

    def test_vector_qr_edges_use_the_invisible_lines_style(self):
        document = self._styles_document([u'Thin Lines', u'<Invisible lines>', u'Wide Lines'])
        self.assertEqual(tb._invisible_lines_id(document).Value, 1)

    def test_invisible_lines_are_found_by_category_whatever_their_name(self):
        document = self._styles_document([u'Thin Lines', u'Líneas invisibles'])
        document.GetElement(_id(1)).GraphicsStyleCategory.Id = _id(-2000064)
        self.assertEqual(tb._invisible_lines_id(document).Value, 1)

    def test_a_region_style_that_is_not_invisible_is_never_chosen(self):
        self.assertFalse(tb._is_invisible_style(types.SimpleNamespace(
            GraphicsStyleCategory=types.SimpleNamespace(Id=_id(-5), Name=u'Thin Lines'))))
        self.assertFalse(tb._is_invisible_style(None))

    def _open_in_editor(self, *titles):
        documents = [types.SimpleNamespace(IsFamilyDocument=True, Title=title) for title in titles]
        documents.append(types.SimpleNamespace(IsFamilyDocument=False, Title=u'Project.rvt'))
        return types.SimpleNamespace(Documents=documents, VersionNumber=u'2025')

    def test_open_family_titles_ignore_the_extension_and_case(self):
        app = self._open_in_editor(u'NOSA Titleblock A3 QR.rfa', u'NOSA Img QR')
        self.assertEqual(tb._open_family_titles(app), {u'nosa titleblock a3 qr', u'nosa img qr'})

    def test_a_titleblock_open_in_the_family_editor_is_left_untouched(self):
        edited, closed = [], []
        project = types.SimpleNamespace(
            EditFamily=lambda family: edited.append(family),
            Application=self._open_in_editor(u'NOSA Titleblock A3 QR.rfa'))
        self._patch(tb, 'element_name', lambda item: item.Name)
        self._patch(tb, '_close', closed.append)
        family = types.SimpleNamespace(IsEditable=True, Name=u'NOSA Titleblock A3 QR')
        status, message = tb._update_family(project, family, u'x.png')
        self.assertEqual(status, 'skip')
        self.assertIn(u'open in the Family Editor', message)
        self.assertEqual((edited, closed), ([], []))

    def test_a_nested_qr_family_open_in_the_editor_stops_before_editing_it(self):
        titleblock = _OpenFamily()
        nested_edits = []
        titleblock.EditFamily = lambda family: nested_edits.append(family)
        project = types.SimpleNamespace(EditFamily=lambda _family: titleblock,
                                        Application=self._open_in_editor(u'NOSA Img QR.rfa'))
        closed = []
        self._patch(tb, 'element_name', lambda item: item.Name)
        self._patch(tb, '_qr_images', lambda *_args, **_kwargs: [])
        self._patch(tb, '_nested_qr_families',
                    lambda _document: [types.SimpleNamespace(Name=u'NOSA Img QR')])
        self._patch(tb, '_close', closed.append)
        family = types.SimpleNamespace(IsEditable=True, Name=u'NOSA Titleblock A1 QR')
        self.assertEqual(tb._update_family(project, family, u'x.png')[0], 'skip')
        self.assertEqual(nested_edits, [])
        self.assertEqual(closed, [titleblock])


    def test_a_family_open_under_another_file_name_is_found_by_identity(self):
        users_copy = _OpenFamily()
        users_copy.IsFamilyDocument = True
        users_copy.Title = u'TB_A1_rev3.rfa'
        project = types.SimpleNamespace(
            EditFamily=lambda _family: users_copy,
            Application=types.SimpleNamespace(Documents=[users_copy], VersionNumber=u'2025'))
        closed = []
        self._patch(tb, 'element_name', lambda item: item.Name)
        self._patch(tb, '_close', closed.append)
        family = types.SimpleNamespace(IsEditable=True, Name=u'NOSA Titleblock A1 QR')
        self.assertEqual(tb._update_family(project, family, u'x.png')[0], 'skip')
        self.assertEqual(closed, [])

    def test_no_family_is_edited_when_the_open_documents_cannot_be_listed(self):
        edited = []
        project = types.SimpleNamespace(EditFamily=edited.append,
                                        Application=types.SimpleNamespace(VersionNumber=u'2025'))
        self._patch(tb, 'element_name', lambda item: item.Name)
        self._patch(tb, 'log_swallowed', lambda *_args: None)
        family = types.SimpleNamespace(IsEditable=True, Name=u'NOSA Titleblock A1 QR')
        self.assertEqual(tb._update_family(project, family, u'x.png')[0], 'skip')
        self.assertEqual(edited, [])


if __name__ == '__main__':
    unittest.main()
