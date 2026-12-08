# -*- coding: utf-8 -*-
"""Runs the plugins' own test folders (plain test_* functions and TestCases) inside the official discover run."""
from __future__ import absolute_import, division, print_function, unicode_literals
import contextlib
import importlib.util
import inspect
import io
import os
import sys
import unittest

_EXT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
_PLUGIN_TEST_DIRS = (
    ('NOSA.tab', 'Reinforcement.panel', 'RebarAutomate.pushbutton', 'tests'),
    ('NOSA.tab', 'Structures.panel', 'ClashViewer.pushbutton', 'tests'),
    ('NOSA.tab', 'Structures.panel', 'Elements.pulldown', 'ElementJoin.pushbutton', 'tests'),
)


def _plugin_test_files():
    for parts in _PLUGIN_TEST_DIRS:
        folder = os.path.join(_EXT, *parts)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if name.startswith('test_') and name.endswith('.py'):
                yield parts[-2], folder, name


class _PluginModuleCase(unittest.TestCase):
    """One plugin test file: loaded in setUpClass, sys.path and sys.modules restored in tearDownClass."""
    folder = None
    filename = None
    module = None

    @classmethod
    def setUpClass(cls):
        cls._saved_path = list(sys.path)
        cls._saved_modules = set(sys.modules)
        for extra in (os.path.join(_EXT, 'lib'), os.path.abspath(os.path.join(cls.folder, '..', 'lib')),
                      cls.folder):
            if extra not in sys.path:
                sys.path.insert(0, extra)
        from tests_support.revit_stubs import permissive_imports
        # a clean fake Revit/.NET per file: stubs another test left behind are set aside, the file's own win
        cls._stubs = permissive_imports()
        cls._stubs.__enter__()
        name = 'plugin_suite_' + os.path.basename(os.path.dirname(cls.folder)).split('.')[0] + '_' + \
            cls.filename[:-3]
        spec = importlib.util.spec_from_file_location(name, os.path.join(cls.folder, cls.filename))
        module = importlib.util.module_from_spec(spec)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                spec.loader.exec_module(module)
        except BaseException:
            cls.tearDownClass()
            raise
        cls.module = module

    @classmethod
    def tearDownClass(cls):
        cls._stubs.__exit__(None, None, None)
        sys.path[:] = cls._saved_path
        for key in set(sys.modules) - cls._saved_modules:
            del sys.modules[key]


def _function_test(func_name):
    def test(self):
        with contextlib.redirect_stdout(io.StringIO()):
            getattr(self.module, func_name)()
    return test


def _testcase_test(class_name):
    def test(self):
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(getattr(self.module, class_name))
        result = unittest.TestResult()
        with contextlib.redirect_stdout(io.StringIO()):
            suite.run(result)
        problems = [u'{}: {}'.format(t, err.strip().splitlines()[-1]) for t, err in result.failures + result.errors]
        self.assertFalse(problems, u'\n'.join(problems))
    return test


def _names_in(folder, filename):
    """test_* functions without parameters and TestCase classes defined in the file (read without importing)."""
    import ast
    with io.open(os.path.join(folder, filename), encoding='utf-8') as handle:
        tree = ast.parse(handle.read())
    funcs, classes = [], []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name.startswith('test_') and not node.args.args:
            funcs.append(node.name)
        elif isinstance(node, ast.ClassDef) and any(
                getattr(b, 'attr', getattr(b, 'id', '')) == 'TestCase' for b in node.bases):
            classes.append(node.name)
    return funcs, classes


def _build():
    for plugin, folder, filename in _plugin_test_files():
        funcs, classes = _names_in(folder, filename)
        attrs = {'folder': folder, 'filename': filename}
        for f in funcs:
            attrs[f] = _function_test(f)
        for c in classes:
            attrs['test_case_' + c] = _testcase_test(c)
        if len(attrs) == 2:
            continue
        class_name = str('Test_{}_{}'.format(plugin.split('.')[0], filename[5:-3]))
        globals()[class_name] = type(class_name, (_PluginModuleCase,), attrs)


_build()


if __name__ == '__main__':
    unittest.main()
