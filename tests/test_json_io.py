# -*- coding: utf-8 -*-
"""The shared JSON writer: non-ASCII text and paths survive, and a failed write changes nothing."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

_LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils import json_io  # noqa: E402

_DATA = {u'author': u'Antonio Vi\u00f1as', u'angle': u'90\u00b0',
         u'folder': u'C:\\Users\\Vi\u00f1as\\Planos \u00d1', u'values': [1, 2.5, True, None]}


def _bytes(path):
    with io.open(path, 'rb') as handle:
        return handle.read()


def _seed(folder, name, payload):
    path = os.path.join(folder, name + u'.json')
    json_io.write_json(path, payload)
    return path


class JsonIoTest(unittest.TestCase):

    def setUp(self):
        self.folder = self._new_folder()

    def _new_folder(self):
        tmp_path = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp_path, True)
        return os.path.join(u'{}'.format(tmp_path), u'carpeta \u00f1 \u00b0')

    def _patch(self, obj, name, value):
        self.addCleanup(setattr, obj, name, getattr(obj, name))
        setattr(obj, name, value)

    def test_round_trip_through_a_non_ascii_path(self):
        path = os.path.join(self.folder, u'configuraci\u00f3n.json')
        json_io.write_json(path, _DATA)
        self.assertEqual(json_io.read_json(path), _DATA)

    def test_the_file_is_utf8_with_the_characters_as_they_are(self):
        path = os.path.join(self.folder, u'a.json')
        json_io.write_json(path, _DATA)
        raw = _bytes(path)
        self.assertIn(u'Vi\u00f1as'.encode('utf-8'), raw)
        self.assertIn(u'\u00b0'.encode('utf-8'), raw)
        self.assertNotIn(b'\\u00', raw)
        self.assertFalse(raw.startswith(b'\xef\xbb\xbf'))

    def test_overwriting_leaves_only_the_new_file(self):
        path = os.path.join(self.folder, u'a.json')
        json_io.write_json(path, {u'n': 1, u'long': u'x' * 500})
        json_io.write_json(path, {u'n': 2})
        self.assertEqual(json_io.read_json(path), {u'n': 2})
        self.assertEqual(os.listdir(self.folder), [u'a.json'])

    def test_data_that_cannot_be_serialised_keeps_the_old_file(self):
        path = os.path.join(self.folder, u'a.json')
        json_io.write_json(path, _DATA)
        before = _bytes(path)
        with self.assertRaises(TypeError):
            json_io.write_json(path, {u'ok': 1, u'bad': object()})
        self.assertEqual(_bytes(path), before)
        self.assertEqual(os.listdir(self.folder), [u'a.json'])

    def test_a_failed_replace_keeps_the_old_file_and_removes_the_temporary_one(self):
        path = os.path.join(self.folder, u'a.json')
        json_io.write_json(path, _DATA)
        before = _bytes(path)

        def _locked(source, target):
            raise OSError('locked')

        self._patch(json_io, '_move_over', _locked)
        self._patch(json_io, '_WAIT_S', 0)
        with self.assertRaises(IOError):
            json_io.write_json(path, {u'n': 2})
        self.assertEqual(_bytes(path), before)
        self.assertEqual(os.listdir(self.folder), [u'a.json'])

    def test_a_short_lock_is_retried(self):
        path = os.path.join(self.folder, u'a.json')
        real, calls = json_io._move_over, []

        def _locked_once(source, target):
            calls.append(target)
            if len(calls) == 1:
                raise OSError('locked')
            real(source, target)

        self._patch(json_io, '_move_over', _locked_once)
        self._patch(json_io, '_WAIT_S', 0)
        json_io.write_json(path, {u'n': 3})
        self.assertEqual(json_io.read_json(path), {u'n': 3})
        self.assertEqual(len(calls), 2)

    def test_files_from_other_editors_and_older_versions_are_read(self):
        for encoding in ['utf-8-sig', 'cp1252']:
            with self.subTest(encoding=encoding):
                folder = self._new_folder()
                os.makedirs(folder)
                path = os.path.join(folder, u'old.json')
                with io.open(path, 'wb') as handle:
                    handle.write(json.dumps(_DATA, ensure_ascii=False).encode(encoding))
                self.assertEqual(json_io.read_json(path), _DATA)

    def test_escaped_ascii_files_are_read(self):
        os.makedirs(self.folder)
        path = os.path.join(self.folder, u'old.json')
        with io.open(path, 'wb') as handle:
            handle.write(json.dumps(_DATA).encode('ascii'))
        self.assertEqual(json_io.read_json(path), _DATA)

    def test_a_broken_file_raises_value_error(self):
        os.makedirs(self.folder)
        path = os.path.join(self.folder, u'broken.json')
        with io.open(path, 'wb') as handle:
            handle.write(b'{"last_folder": "C:\\Users\\')
        with self.assertRaises(ValueError):
            json_io.read_json(path)

    def test_rename_to_the_same_name_keeps_the_file(self):
        path = _seed(self.folder, u'Set \u00d1', {u'name': u'Set \u00d1', u'sheet_ids': [u'1']})
        self.assertIs(json_io.rename_json(path, path, u'Set \u00d1'), False)
        self.assertEqual(json_io.read_json(path)[u'sheet_ids'], [u'1'])

    def test_rename_moves_the_file_and_updates_the_name(self):
        old = _seed(self.folder, u'old', {u'name': u'old', u'sheet_ids': [u'1']})
        new = os.path.join(self.folder, u'new.json')
        self.assertIs(json_io.rename_json(old, new, u'new'), True)
        self.assertFalse(os.path.exists(old))
        self.assertEqual(json_io.read_json(new), {u'name': u'new', u'sheet_ids': [u'1']})

    def test_rename_never_overwrites_another_file(self):
        old = _seed(self.folder, u'old', {u'name': u'old'})
        taken = _seed(self.folder, u'taken', {u'name': u'taken'})
        self.assertIs(json_io.rename_json(old, taken, u'taken'), False)
        self.assertEqual(json_io.read_json(old), {u'name': u'old'})
        self.assertEqual(json_io.read_json(taken), {u'name': u'taken'})

    def test_rename_of_a_missing_file_is_false(self):
        self.assertIs(json_io.rename_json(os.path.join(self.folder, u'x.json'),
                                          os.path.join(self.folder, u'y.json'), u'y'), False)

    def test_rename_that_only_changes_the_letter_case(self):
        old = _seed(self.folder, u'Piles', {u'name': u'Piles', u'v': 1})
        new = os.path.join(self.folder, u'piles.json')
        self.assertIs(json_io.rename_json(old, new, u'piles'), True)
        self.assertIn(u'piles.json', os.listdir(self.folder))
        self.assertNotIn(u'Piles.json', os.listdir(self.folder))
        self.assertEqual(json_io.read_json(new)[u'v'], 1)


if __name__ == '__main__':
    unittest.main()
