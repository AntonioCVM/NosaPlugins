# -*- coding: utf-8 -*-
"""Reports Revit API names used by the extension that are not in every API from 2024 to 2027.

    python tools/check_api_names.py            exit code 1 when something is reported

Static references (DB.Type.Member, imports, getattr with a literal, "OST_..." strings)
are checked against the exact type. Members called on a variable are only checked by
name, because the type is not known without running Revit: a name that exists on some
other API type is not reported.

A guarded fallback for an older or newer API is silenced on its own line:
    x = settings.OldProperty  # api-ok: guarded by hasattr
Known problems waiting for a decision are listed in tools/api_surface/pending.txt.
"""
import ast
import gzip
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SURFACE = os.path.join(ROOT, 'tools', 'api_surface')
DATA = os.path.join(SURFACE, 'revit_api_2024_2027.json.gz')
PENDING = os.path.join(SURFACE, 'pending.txt')
NOT_REVIT = os.path.join(SURFACE, 'not_revit_names.txt')

YEARS = (2024, 2025, 2026, 2027)
FULL = 15
SOURCES = ('NOSA.tab', 'lib', 'hooks', 'startup.py')
SKIP_DIRS = {'__pycache__', 'tests', 'tests_support', 'docs', 'tools', '.git', '.claude'}
OBJECT_MEMBERS = {'ToString', 'Equals', 'GetHashCode', 'GetType', 'ReferenceEquals', 'CompareTo',
                  'HasFlag', 'Dispose', 'Message', 'StackTrace', 'InnerException'}
PASCAL = re.compile(r'^(?:get_|set_)?([A-Z]\w*)$')
CONSTANT = re.compile(r'^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$')
BIP = 'Autodesk.Revit.DB.BuiltInParameter'
BIC = 'Autodesk.Revit.DB.BuiltInCategory'


class Api(object):
    def __init__(self, path=DATA):
        with gzip.open(path) as stream:
            self.types = json.loads(stream.read().decode('utf-8'))
        self.namespaces = {}
        self.member_names = {}
        for name, info in self.types.items():
            parts = name.split('.')
            for cut in range(1, len(parts)):
                prefix = '.'.join(parts[:cut])
                self.namespaces[prefix] = self.namespaces.get(prefix, 0) | info['y']
            for member, mask in info['m'].items():
                self.member_names[member] = self.member_names.get(member, 0) | mask

    def member(self, type_name, member):
        """Years in which the type, or one of its base types, has the member."""
        if member in OBJECT_MEMBERS:
            return FULL
        mask = 0
        while type_name in self.types:
            mask |= self.types[type_name]['m'].get(member, 0)
            type_name = self.types[type_name]['b']
        return mask

    def walk(self, parts):
        """(dotted name, years) of the first part of an Autodesk path that is not always there."""
        path = parts[0]
        for part in parts[1:]:
            child = path + '.' + part
            if child in self.types:
                mask = self.types[child]['y']
            elif child in self.namespaces and path not in self.types:
                mask = self.namespaces[child]
            elif path in self.types:
                mask = self.member(path, part)
                return None if mask == FULL else (child, mask)
            else:
                return child, 0
            if mask != FULL:
                return child, mask
            path = child
        return None


def _chain(node):
    """['a', 'b', 'c'] for the expression a.b.c, None when it starts with anything but a name."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return parts[::-1]


def _string(node):
    value = getattr(node, 'value', None) if isinstance(node, ast.Constant) else None
    return value if isinstance(value, str) else None


def _revit(path):
    return path == 'Autodesk' or path.startswith('Autodesk.Revit')


class Module(object):
    def __init__(self, tree):
        self.tree = tree
        self.imports = {}   # local name -> dotted path it was imported as
        nodes = list(ast.walk(tree))
        for node in nodes:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    local = alias.asname or alias.name.split('.')[0]
                    self.imports[local] = alias.name if alias.asname else local
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                base = 'Autodesk.Revit' if node.module == 'pyrevit' else node.module
                for alias in node.names:
                    if node.module == 'pyrevit' and alias.name not in ('DB', 'UI'):
                        base_name = node.module
                    else:
                        base_name = base
                    self.imports[alias.asname or alias.name] = base_name + '.' + alias.name
        self.imports.setdefault('DB', 'Autodesk.Revit.DB')
        for node in nodes:   # DBS = DB.Structure
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                path = self.resolve(_chain(node.value))
                if path and _revit(path):
                    self.imports.setdefault(node.targets[0].id, path)
        self.nodes = nodes

    def resolve(self, parts):
        if not parts or parts[0] not in self.imports:
            return None
        return '.'.join([self.imports[parts[0]]] + parts[1:])


def defined_names(trees, xaml_texts):
    """Names the extension declares itself, so they are not mistaken for API members."""
    names = set()
    for tree in trees:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names.add(node.name)
                if isinstance(node, ast.ClassDef):
                    for item in node.body:
                        if isinstance(item, ast.Assign):
                            names.update(t.id for t in item.targets if isinstance(t, ast.Name))
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) \
                    and isinstance(node.value, ast.Name) and node.value.id == 'self':
                names.add(node.attr)
    for text in xaml_texts:
        names.update(re.findall(r'\b(?:x:)?Name="(\w+)"', text))
    return names


def check_module(api, module, known, silenced_lines=()):
    """[(line, name, years mask)] for one parsed file."""
    found = {}

    def report(node, name, mask):
        if node.lineno not in silenced_lines:
            found[(node.lineno, name)] = mask

    inner = {id(n.value) for n in module.nodes if isinstance(n, ast.Attribute)}
    for node in module.nodes:
        if isinstance(node, ast.ImportFrom) and node.module and _revit(node.module) and not node.level:
            for alias in node.names:
                if alias.name != '*':
                    problem = api.walk((node.module + '.' + alias.name).split('.'))
                    if problem:
                        report(node, problem[0], problem[1])
        elif isinstance(node, ast.Attribute):
            parts = _chain(node)
            path = module.resolve(parts)
            if path is not None:
                if id(node) not in inner and _revit(path):
                    problem = api.walk(path.split('.'))
                    if problem:
                        report(node, problem[0], problem[1])
                continue
            match = PASCAL.match(node.attr)
            if not match or isinstance(node.ctx, ast.Store) or match.group(1).isupper():
                continue
            name = match.group(1)
            if name in known or name in OBJECT_MEMBERS:
                continue
            mask = api.member_names.get(name, 0)
            if mask != FULL:
                report(node, name, mask)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id == 'getattr' and len(node.args) > 1:
            path = module.resolve(_chain(node.args[0]))
            member = _string(node.args[1])
            if path and member and path in api.types:
                mask = api.member(path, member)
                if mask != FULL:
                    report(node, path + '.' + member, mask)
        else:
            text = _string(node)
            if text and CONSTANT.match(text):
                if text.startswith('OST_'):
                    owner = BIC
                elif text.split('_')[0] in ('REBAR', 'STRUCTURAL', 'CLEAR', 'ELEM', 'CURVE'):
                    owner = BIP
                else:
                    continue
                mask = api.member(owner, text)
                if mask != FULL:
                    report(node, owner + '.' + text, mask)
    return sorted((line, name, mask) for (line, name), mask in found.items())


def source_files(root):
    for top in SOURCES:
        path = os.path.join(root, top)
        if os.path.isfile(path):
            yield path
        for base, dirs, names in os.walk(path):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for name in sorted(names):
                if name.endswith(('.py', '.xaml')):
                    yield os.path.join(base, name)


def _read_list(path):
    if not os.path.exists(path):
        return []
    with io.open(path, encoding='utf-8') as stream:
        return [line.split('#')[0].strip() for line in stream if line.split('#')[0].strip()]


def scan(root=ROOT, api=None):
    """[(relative path, line, name, years mask)] for the whole extension."""
    api = api or Api()
    modules, xaml_texts, problems = [], [], []
    for path in source_files(root):
        with io.open(path, encoding='utf-8-sig', errors='replace') as stream:
            text = stream.read()
        if path.endswith('.xaml'):
            xaml_texts.append(text)
            continue
        rel = os.path.relpath(path, root).replace('\\', '/')
        try:
            tree = ast.parse(text, rel)
        except SyntaxError as error:
            problems.append((rel, error.lineno, 'SyntaxError: ' + str(error.msg), 0))
            continue
        silenced = {no for no, line in enumerate(text.split('\n'), 1) if '# api-ok:' in line}
        modules.append((rel, Module(tree), silenced))
    known = defined_names([m.tree for _, m, _ in modules], xaml_texts) | set(_read_list(NOT_REVIT))
    for rel, module, silenced in modules:
        problems.extend((rel, line, name, mask) for line, name, mask in check_module(api, module, known, silenced))
    return problems


def split_pending(problems, pending):
    """(new problems, pending entries that no longer match anything). Entry: "path name"."""
    entries = set(pending)
    new = [p for p in problems if u'{} {}'.format(p[0], p[2]) not in entries]
    seen = {u'{} {}'.format(p[0], p[2]) for p in problems}
    return new, sorted(entries - seen)


def years(mask):
    present = [str(y) for i, y in enumerate(YEARS) if mask & (1 << i)]
    return 'only in ' + ', '.join(present) if present else 'not in any year'


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    new, stale = split_pending(scan(), _read_list(PENDING))
    for rel, line, name, mask in new:
        print(u'{}:{}  {}  ({})'.format(rel, line, name, years(mask)))
    for entry in stale:
        print(u'pending.txt: no longer found, remove the entry: ' + entry)
    print(u'{} API name problem(s), {} stale pending entr(y/ies)'.format(len(new), len(stale)))
    return 1 if new or stale else 0


if __name__ == '__main__':
    sys.exit(main())
