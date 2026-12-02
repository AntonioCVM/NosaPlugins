# -*- coding: utf-8 -*-
"""The one way NOSA tools read and write JSON files: UTF-8, and never left half-written."""
import io
import json
import os
import time
import uuid

try:
    _TEXT = unicode
except NameError:
    _TEXT = str  # CPython 3 compat

_ATTEMPTS = 5
_WAIT_S = 0.1


def dumps(data, indent=2, sort_keys=False):
    """JSON text with non-ASCII characters kept as they are."""
    separators = (u',', u': ') if indent is not None else None
    # ensure_ascii=True makes IronPython 2.7 try to utf-8 decode text that holds an n-tilde, and fail
    text = json.dumps(data, indent=indent, sort_keys=sort_keys, ensure_ascii=False,
                      separators=separators)
    return text if isinstance(text, _TEXT) else text.decode('utf-8')


def write_json(path, data, indent=2, sort_keys=False):
    """Replace the file in one step; raises IOError/OSError/TypeError and keeps the old file."""
    text = dumps(data, indent=indent, sort_keys=sort_keys)
    folder = os.path.dirname(path)
    if folder and not os.path.isdir(folder):
        os.makedirs(folder)
    temp = u'{}.{}.tmp'.format(path, uuid.uuid4().hex[:8])
    try:
        with io.open(temp, 'w', encoding='utf-8') as handle:
            handle.write(text)
        _replace(temp, path)
    finally:
        if os.path.isfile(temp):
            os.remove(temp)


def read_json(path):
    """Load a JSON file; also reads the ANSI files older versions could leave behind."""
    with io.open(path, 'rb') as handle:
        raw = handle.read()
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeError:
        text = raw.decode('cp1252')
    return json.loads(text)


def rename_json(old_path, new_path, new_name):
    """Move a JSON file to a new name and set its "name"; False (nothing touched) if missing, same name or taken."""
    if not os.path.isfile(old_path):
        return False
    same_file = os.path.normcase(os.path.abspath(old_path)) == os.path.normcase(os.path.abspath(new_path))
    if os.path.abspath(old_path) == os.path.abspath(new_path):
        return False                # same name: nothing to do (never delete the only copy)
    if not same_file and os.path.exists(new_path):
        return False                # another file already has that name
    data = read_json(old_path)
    data['name'] = new_name
    temp = u'{}.{}.tmp'.format(old_path, uuid.uuid4().hex[:8])
    write_json(temp, data)
    try:
        if same_file:
            os.remove(old_path)     # only the letter case differs: one file on Windows
        _replace(temp, new_path)
        if not same_file:
            os.remove(old_path)
    finally:
        if os.path.isfile(temp):
            os.remove(temp)
    return True


def _replace(source, target):
    """Move source over target, waiting out the short locks of antivirus and file sync tools."""
    for attempt in range(1, _ATTEMPTS + 1):
        try:
            _move_over(source, target)
            return
        except Exception as error:
            if attempt == _ATTEMPTS:
                raise IOError(u'Could not replace {}: {}'.format(target, error))
            time.sleep(_WAIT_S * attempt)


def _move_over(source, target):
    replace = getattr(os, 'replace', None)
    if replace is not None:
        replace(source, target)
        return
    from System.IO import File  # IronPython 2.7 has no os.replace
    if File.Exists(target):
        File.Replace(source, target, None)
    else:
        File.Move(source, target)
