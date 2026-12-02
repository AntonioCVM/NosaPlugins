# -*- coding: utf-8 -*-
"""Phase 3: profile a RebarAutomate run. Wraps every function of the plugin and nosa_utils modules with a timer
(inclusive and self time, call counts) through the ON_UI hook of ra_harness.py, then runs it.
Same scope variables as ra_harness.py (MODE, IDS, CONTROLS, OVERRIDES, ROLLBACK, EXT_ROOT, PYREVIT). Result: RESULT."""
import os
import sys
import json
import time
import types

_stack = []
_stats = {}
TOP = 30


def _wrap(qualname, fn):
    def timed(*args, **kwargs):
        frame = [0.0]
        _stack.append(frame)
        t0 = time.time()
        try:
            return fn(*args, **kwargs)
        finally:
            total = time.time() - t0
            _stack.pop()
            row = _stats.setdefault(qualname, [0, 0.0, 0.0])
            row[0] += 1
            row[1] += total
            row[2] += total - frame[0]
            if _stack:
                _stack[-1][0] += total
    timed.__name__ = getattr(fn, '__name__', 'timed')
    timed._perf_wrapped = True
    return timed


def _instrument(module):
    name = module.__name__
    for attr in list(vars(module)):
        value = getattr(module, attr, None)
        if isinstance(value, types.FunctionType) and getattr(value, '__module__', name) == name \
                and not getattr(value, '_perf_wrapped', False):
            setattr(module, attr, _wrap(name + '.' + attr, value))
        elif isinstance(value, type) and getattr(value, '__module__', None) == name:
            for meth, func in list(vars(value).items()):
                if isinstance(func, types.FunctionType) and not meth.startswith('__'):
                    try:
                        setattr(value, meth, _wrap(name + '.' + attr + '.' + meth, func))
                    except (TypeError, AttributeError):
                        pass


def _scan():
    ra_lib = os.path.join(EXT_ROOT, 'NOSA.tab', 'Reinforcement.panel', 'RebarAutomate.pushbutton', 'lib')
    lib = os.path.join(EXT_ROOT, 'lib')
    for mod in list(sys.modules.values()):
        path = getattr(mod, '__file__', None) or ''
        if mod is not None and (path.startswith(ra_lib) or path.startswith(os.path.join(lib, 'nosa_utils'))):
            _instrument(mod)


def ON_UI(ui):
    _scan()


T0 = time.time()
execfile(os.path.join(EXT_ROOT, 'tools', 'revit_harness', 'ra_harness.py'), globals())
WALL = time.time() - T0
rows = sorted(_stats.items(), key=lambda kv: -kv[1][2])[:TOP]
PROFILE = [{'fn': k, 'calls': v[0], 'self_ms': round(v[2] * 1000), 'total_ms': round(v[1] * 1000)} for k, v in rows]
RESULT = json.dumps({'wall_ms': round(WALL * 1000), 'profile': PROFILE,
                     'run': (RESULT[:200] if isinstance(RESULT, basestring) else None)})
