# -*- coding: utf-8 -*-
"""The shared JSON writer: non-ASCII text and paths survive, and a failed write changes nothing."""
import io
import json
import os
import sys

import pytest

_LIB = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)

from nosa_utils import json_io  # noqa: E402

_DATA = {u'author': u'Antonio Vi\u00f1as', u'angle': u'90\u00b0',
         u'folder': u'C:\\Users\\Vi\u00f1as\\Planos \u00d1', u'values': [1, 2.5, True, None]}


@pytest.fixture
def folder(tmp_path):
    return os.path.join(u'{}'.format(tmp_path), u'carpeta \u00f1 \u00b0')


def _bytes(path):
    with io.open(path, 'rb') as handle:
        return handle.read()


def test_round_trip_through_a_non_ascii_path(folder):
    path = os.path.join(folder, u'configuraci\u00f3n.json')
    json_io.write_json(path, _DATA)
    assert json_io.read_json(path) == _DATA


def test_the_file_is_utf8_with_the_characters_as_they_are(folder):
    path = os.path.join(folder, u'a.json')
    json_io.write_json(path, _DATA)
    raw = _bytes(path)
    assert u'Vi\u00f1as'.encode('utf-8') in raw and u'\u00b0'.encode('utf-8') in raw
    assert b'\\u00' not in raw and not raw.startswith(b'\xef\xbb\xbf')


def test_overwriting_leaves_only_the_new_file(folder):
    path = os.path.join(folder, u'a.json')
    json_io.write_json(path, {u'n': 1, u'long': u'x' * 500})
    json_io.write_json(path, {u'n': 2})
    assert json_io.read_json(path) == {u'n': 2}
    assert os.listdir(folder) == [u'a.json']


def test_data_that_cannot_be_serialised_keeps_the_old_file(folder):
    path = os.path.join(folder, u'a.json')
    json_io.write_json(path, _DATA)
    before = _bytes(path)
    with pytest.raises(TypeError):
        json_io.write_json(path, {u'ok': 1, u'bad': object()})
    assert _bytes(path) == before and os.listdir(folder) == [u'a.json']


def test_a_failed_replace_keeps_the_old_file_and_removes_the_temporary_one(folder, monkeypatch):
    path = os.path.join(folder, u'a.json')
    json_io.write_json(path, _DATA)
    before = _bytes(path)

    def _locked(source, target):
        raise OSError('locked')

    monkeypatch.setattr(json_io, '_move_over', _locked)
    monkeypatch.setattr(json_io, '_WAIT_S', 0)
    with pytest.raises(IOError):
        json_io.write_json(path, {u'n': 2})
    assert _bytes(path) == before and os.listdir(folder) == [u'a.json']


def test_a_short_lock_is_retried(folder, monkeypatch):
    path = os.path.join(folder, u'a.json')
    real, calls = json_io._move_over, []

    def _locked_once(source, target):
        calls.append(target)
        if len(calls) == 1:
            raise OSError('locked')
        real(source, target)

    monkeypatch.setattr(json_io, '_move_over', _locked_once)
    monkeypatch.setattr(json_io, '_WAIT_S', 0)
    json_io.write_json(path, {u'n': 3})
    assert json_io.read_json(path) == {u'n': 3} and len(calls) == 2


@pytest.mark.parametrize('encoding', ['utf-8-sig', 'cp1252'])
def test_files_from_other_editors_and_older_versions_are_read(folder, encoding):
    os.makedirs(folder)
    path = os.path.join(folder, u'old.json')
    with io.open(path, 'wb') as handle:
        handle.write(json.dumps(_DATA, ensure_ascii=False).encode(encoding))
    assert json_io.read_json(path) == _DATA


def test_escaped_ascii_files_are_read(folder):
    os.makedirs(folder)
    path = os.path.join(folder, u'old.json')
    with io.open(path, 'wb') as handle:
        handle.write(json.dumps(_DATA).encode('ascii'))
    assert json_io.read_json(path) == _DATA


def test_a_broken_file_raises_value_error(folder):
    os.makedirs(folder)
    path = os.path.join(folder, u'broken.json')
    with io.open(path, 'wb') as handle:
        handle.write(b'{"last_folder": "C:\\Users\\')
    with pytest.raises(ValueError):
        json_io.read_json(path)


def _seed(folder, name, payload):
    path = os.path.join(folder, name + u'.json')
    json_io.write_json(path, payload)
    return path


def test_rename_to_the_same_name_keeps_the_file(folder):
    path = _seed(folder, u'Set \u00d1', {u'name': u'Set \u00d1', u'sheet_ids': [u'1']})
    assert json_io.rename_json(path, path, u'Set \u00d1') is False
    assert json_io.read_json(path)[u'sheet_ids'] == [u'1']


def test_rename_moves_the_file_and_updates_the_name(folder):
    old = _seed(folder, u'old', {u'name': u'old', u'sheet_ids': [u'1']})
    new = os.path.join(folder, u'new.json')
    assert json_io.rename_json(old, new, u'new') is True
    assert not os.path.exists(old)
    assert json_io.read_json(new) == {u'name': u'new', u'sheet_ids': [u'1']}


def test_rename_never_overwrites_another_file(folder):
    old = _seed(folder, u'old', {u'name': u'old'})
    taken = _seed(folder, u'taken', {u'name': u'taken'})
    assert json_io.rename_json(old, taken, u'taken') is False
    assert json_io.read_json(old) == {u'name': u'old'}
    assert json_io.read_json(taken) == {u'name': u'taken'}


def test_rename_of_a_missing_file_is_false(folder):
    assert json_io.rename_json(os.path.join(folder, u'x.json'), os.path.join(folder, u'y.json'), u'y') is False


def test_rename_that_only_changes_the_letter_case(folder):
    old = _seed(folder, u'Piles', {u'name': u'Piles', u'v': 1})
    new = os.path.join(folder, u'piles.json')
    assert json_io.rename_json(old, new, u'piles') is True
    assert u'piles.json' in os.listdir(folder) and u'Piles.json' not in os.listdir(folder)
    assert json_io.read_json(new)[u'v'] == 1
