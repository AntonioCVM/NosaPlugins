# -*- coding: utf-8 -*-
"""SheetExportHub exporters: output folder creation and locked-PDF rename failure (Block 21a)."""
import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_LIB = os.path.join(ROOT, 'lib')
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from tests_support import revit_stubs  # noqa: E402

_EXPORTERS = os.path.join(ROOT, 'NOSA.tab', 'Documentation.panel', 'SheetExportHub.pushbutton',
                          'lib', 'exporters.py')


class _Config(object):
    @staticmethod
    def preset(name):
        return {'pdf_raster_quality': 1}


class _Utils(object):
    @staticmethod
    def clear_cache():
        pass

    @staticmethod
    def sanitize_filename(name):
        return name


def _load_exporters():
    sibling_stubs = {
        'config': revit_stubs.stub_module('config', {'Config': _Config}),
        'utils': revit_stubs.stub_module('utils', {'Utils': _Utils}),
        'file_bundle': revit_stubs.stub_module('file_bundle'),
    }
    saved = dict((k, sys.modules[k]) for k in sibling_stubs if k in sys.modules)
    sys.modules.update(sibling_stubs)
    try:
        with revit_stubs.permissive_imports():
            return revit_stubs.load_module('t_sehub_exporters_fixes', _EXPORTERS)
    finally:
        for key in sibling_stubs:
            del sys.modules[key]
        sys.modules.update(saved)


exporters = _load_exporters()


class _RecordingLogger(object):
    def __init__(self):
        self.warnings = []

    def warning(self, message, exception=None):
        self.warnings.append(message)

    def info(self, message):
        pass

    def error(self, message, exception=None):
        pass


class _Element(object):
    Id = 1
    Name = u'Plan'
    SheetNumber = u'S-01'


class _FakeDoc(object):
    """doc.Export stand-in that writes a temporary PDF like Revit does."""

    TEMP_NAME = u'Revit temp - Sheet - S-01.pdf'

    def Export(self, folder, view_ids, options):
        with open(os.path.join(folder, self.TEMP_NAME), 'wb') as f:
            f.write(b'%PDF-1.4')
        return True


class _ExportersTestBase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._saved_logger = exporters.logger
        self.log = _RecordingLogger()
        exporters.logger = self.log

    def tearDown(self):
        exporters.logger = self._saved_logger
        shutil.rmtree(self.tmp)

    def _manager(self, folder, is_views=False, elements=None):
        mgr = exporters.ExportManager(_FakeDoc(), elements or [], None, folder, {'pdf': True},
                                      'Standard', is_views=is_views)
        mgr.progress_callback = None
        return mgr


class EnsureOutputFolderTests(_ExportersTestBase):

    def test_missing_nested_folder_is_created(self):
        folder = os.path.join(self.tmp, u'Deliveries', u'Rev A')
        messages = []
        self.assertIsNone(self._manager(folder)._ensure_output_folder(messages.append))
        self.assertTrue(os.path.isdir(folder))
        self.assertEqual(len(messages), 1)

    def test_existing_folder_is_left_alone(self):
        messages = []
        self.assertIsNone(self._manager(self.tmp)._ensure_output_folder(messages.append))
        self.assertEqual(messages, [])

    def test_folder_under_a_regular_file_returns_an_error(self):
        blocker = os.path.join(self.tmp, u'not_a_folder.txt')
        with open(blocker, 'wb') as f:
            f.write(b'x')
        folder = os.path.join(blocker, u'Sub')
        error = self._manager(folder)._ensure_output_folder(None)
        self.assertTrue(error.startswith("Error: could not create output folder"))
        self.assertFalse(os.path.exists(folder))

    def test_export_all_stops_when_the_folder_cannot_be_created(self):
        blocker = os.path.join(self.tmp, u'not_a_folder.txt')
        with open(blocker, 'wb') as f:
            f.write(b'x')
        ok, message = self._manager(os.path.join(blocker, u'Sub')).export_all()
        self.assertFalse(ok)
        self.assertTrue(message.startswith("Error: could not create output folder"))


class PdfRenameTests(_ExportersTestBase):

    def _lock_target(self, filename):
        # A directory with the target name makes os.remove / os.rename raise, like an open PDF.
        os.mkdir(os.path.join(self.tmp, filename + u'.pdf'))

    def _assert_normal_path(self, export):
        self.assertTrue(export(_Element(), u'S-01 Plan'))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, u'S-01 Plan.pdf')))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, _FakeDoc.TEMP_NAME)))

    def _assert_locked_path(self, export):
        self._lock_target(u'S-01 Plan')
        self.assertFalse(export(_Element(), u'S-01 Plan'))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, _FakeDoc.TEMP_NAME)))
        self.assertTrue(self.log.warnings)

    def test_sheet_pdf_success_renames_the_temporary_file(self):
        self._assert_normal_path(self._manager(self.tmp).export_sheet_pdf)

    def test_sheet_pdf_locked_target_fails_and_removes_the_orphan(self):
        self._assert_locked_path(self._manager(self.tmp).export_sheet_pdf)

    def test_view_pdf_success_renames_the_temporary_file(self):
        self._assert_normal_path(self._manager(self.tmp, is_views=True).export_view_pdf)

    def test_view_pdf_locked_target_fails_and_removes_the_orphan(self):
        self._assert_locked_path(self._manager(self.tmp, is_views=True).export_view_pdf)


if __name__ == '__main__':
    unittest.main()
