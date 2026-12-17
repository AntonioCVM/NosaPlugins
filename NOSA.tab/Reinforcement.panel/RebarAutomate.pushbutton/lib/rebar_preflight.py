# -*- coding: utf-8 -*-
"""Checks run before a generation: the bar sizes the form asks for against the project's bar types."""
from __future__ import absolute_import, print_function, unicode_literals

_DIA_TOKENS = (u'dia', u'diameter')


def diameter_values(values):
    """Sorted bar diameters (mm) the form asks for: positive numbers under keys such as bar_dia or dia_x."""
    found = set()
    for key, value in values.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if value > 0 and any(token in _DIA_TOKENS for token in key.lower().split(u'_')):
            found.add(float(value))
    return sorted(found)


def missing_bar_diameters(doc, values, find_bar_type):
    """The requested diameters with no RebarBarType in the project, by find_bar_type(doc, mm)."""
    return [dia for dia in diameter_values(values) if find_bar_type(doc, dia) is None]


def missing_message(diameters):
    """Text for the confirmation shown when the project lacks bar types for some requested sizes."""
    sizes = u', '.join(u'{:g} mm'.format(d) for d in diameters)
    return (u'The project has no bar type for: {}.\n\nBars of those sizes will be skipped. '
            u'Load or create the bar types first (Structure tab, Reinforcement Settings), or continue '
            u'anyway.'.format(sizes))
