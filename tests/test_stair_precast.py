# -*- coding: utf-8 -*-
"""stair_host precast detection (Block 17a): precast stair system families are not reinforced."""
from __future__ import absolute_import, division, print_function, unicode_literals
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, '..', 'lib'))
from nosa_utils.bootstrap import load_module  # noqa: E402

stair_host = load_module('test_stair_host_precast', os.path.join(
    _HERE, '..', 'NOSA.tab', 'Reinforcement.panel', 'RebarAutomate.pushbutton', 'lib', 'stair_host.py'))


class PrecastFamilyNameTest(unittest.TestCase):

    def test_precast_stair_is_precast(self):
        self.assertTrue(stair_host.is_precast_family_name(u'Precast Stair'))

    def test_cast_in_place_stair_is_not_precast(self):
        self.assertFalse(stair_host.is_precast_family_name(u'Cast-In-Place Stair'))

    def test_assembled_stair_is_not_precast(self):
        self.assertFalse(stair_host.is_precast_family_name(u'Assembled Stair'))

    def test_spanish_localised_name_is_precast(self):
        self.assertTrue(stair_host.is_precast_family_name(u'Escalera prefabricada'))

    def test_empty_and_none_are_not_precast(self):
        self.assertFalse(stair_host.is_precast_family_name(u''))
        self.assertFalse(stair_host.is_precast_family_name(None))


if __name__ == '__main__':
    unittest.main()
