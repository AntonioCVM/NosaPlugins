# -*- coding: utf-8 -*-
"""Members that left the API (2025-2027): both the old and the new branch."""
import os
import sys

import pytest

_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(_ROOT, 'lib'))
_REBAR_LIB = os.path.join(_ROOT, 'NOSA.tab', 'Reinforcement.panel', 'RebarAutomate.pushbutton', 'lib')
_PARAM_LIB = os.path.join(_ROOT, 'NOSA.tab', 'Data.panel', 'ParameterHub.pushbutton', 'lib')

from tests_support import revit_stubs  # noqa: E402
from tests_support.revit_stubs import Namespace  # noqa: E402


def _load(name, folder, filename):
    if folder not in sys.path:
        sys.path.append(folder)
    return revit_stubs.load_module(name, os.path.join(folder, filename))


shape_images = _load('api2027_shape_images', _REBAR_LIB, 'shape_images.py')
rebar_batch = _load('api2027_rebar_batch', _REBAR_LIB, 'rebar_batch.py')

_METHOD = Namespace(NumberBarsIndividually=0, AssignUniqueNumberPerSet=1, MatchSetsWithIdenticalBars=2)


class _Shape2027(object):
    def GetTerminationsData(self):
        return Namespace(HookAngleAtStart=135, HookAngleAtEnd=0)


class _Shape2025(object):
    def GetDefaultHookAngle(self, end):
        return (90, 180)[end]


def test_hook_angle_reads_terminations_data_from_2026():
    assert [shape_images._hook_angle(_Shape2027(), end) for end in (0, 1)] == [135, 0]


def test_hook_angle_falls_back_before_2026():
    assert [shape_images._hook_angle(_Shape2025(), end) for end in (0, 1)] == [90, 180]


def _use_settings(monkeypatch, settings):
    dbs = Namespace(ReinforcementNumberingMethod=_METHOD,
                    ReinforcementSettings=Namespace(GetReinforcementSettings=lambda doc: settings))
    db = revit_stubs.stub_module('Autodesk.Revit.DB', {'Structure': dbs})
    monkeypatch.setitem(sys.modules, 'Autodesk', revit_stubs.stub_module('Autodesk'))
    monkeypatch.setitem(sys.modules, 'Autodesk.Revit', revit_stubs.stub_module('Autodesk.Revit', {'DB': db}))
    monkeypatch.setitem(sys.modules, 'Autodesk.Revit.DB', db)


@pytest.mark.parametrize('before, after, changed', [(0, 1, True), (1, 1, False), (2, 2, False)])
def test_numbering_method_from_2026(monkeypatch, before, after, changed):
    settings = Namespace(NumberingMethod=before, RebarVaryingLengthNumberSuffix=rebar_batch.SUBMARK_SUFFIX)
    _use_settings(monkeypatch, settings)
    assert rebar_batch.ensure_varying_submarks(None) is changed
    assert settings.NumberingMethod == after
    assert not hasattr(settings, 'NumberVaryingLengthRebarsIndividually')


@pytest.mark.parametrize('individually, changed', [(True, True), (False, False)])
def test_numbering_switch_before_2026(monkeypatch, individually, changed):
    settings = Namespace(NumberVaryingLengthRebarsIndividually=individually,
                         RebarVaryingLengthNumberSuffix=rebar_batch.SUBMARK_SUFFIX)
    _use_settings(monkeypatch, settings)
    assert rebar_batch.ensure_varying_submarks(None) is changed
    assert settings.NumberVaryingLengthRebarsIndividually is False
    assert not hasattr(settings, 'NumberingMethod')


def test_parameter_group_label():
    with revit_stubs.permissive_imports():
        inspector = _load('api2027_param_inspector', _PARAM_LIB, 'logic_param_inspector.py')
    inspector.DB = Namespace(LabelUtils=Namespace(GetLabelForGroup=lambda group: u'Identity Data'))

    def definition(empty):
        return Namespace(GetGroupTypeId=lambda: Namespace(Empty=lambda: empty))

    assert inspector._group_label(definition(False)) == u'Identity Data'
    assert inspector._group_label(definition(True)) == u'Other'
