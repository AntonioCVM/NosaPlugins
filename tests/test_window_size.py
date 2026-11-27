# -*- coding: utf-8 -*-
"""NOSAWindow must never restore or save a degenerate window size."""
import ast
import io
import os

_BASE_WINDOW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'lib', 'nosa_utils', 'base_window.py')


def _load_predicate():
    """Extract the pure function: importing base_window needs pyRevit and WPF."""
    tree = ast.parse(io.open(_BASE_WINDOW, encoding='utf-8').read())
    wanted = [node for node in tree.body
              if (isinstance(node, ast.FunctionDef) and node.name == 'is_usable_window_size')
              or (isinstance(node, ast.Assign) and node.targets[0].id == '_MIN_RESTORED_SIZE')]
    scope = {}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), _BASE_WINDOW, 'exec'), scope)
    return scope['is_usable_window_size']


def test_zero_and_small_sizes_are_ignored():
    usable = _load_predicate()
    assert not usable(0.0, 0.0)
    assert not usable(0.0, 680.0)
    assert not usable(460.0, 299.0)
    assert not usable(299.0, 680.0)


def test_normal_sizes_are_kept():
    usable = _load_predicate()
    assert usable(300.0, 300.0)
    assert usable(460.0, 680.0)
