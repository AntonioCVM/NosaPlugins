# -*- coding: utf-8 -*-
import re

_SECTION_TOKEN = re.compile(u'^(?:s(?:235|275|355|420|460)(?:jr|j0|j2|k2|n|nl)?|(?:chs|rhs|shs|hea|heb|hem|ipe|ipn|upn|uc|ub|pfc)\\d*)$')


def steel_name_hint(name):
    """True when a material name looks like structural steel (steel, acero, S355, HEB200, CHS...)."""
    text = (name or u'').lower()
    if u'steel' in text or u'acero' in text:
        return True
    return any(_SECTION_TOKEN.match(token) for token in re.split(u'[^a-z0-9]+', text) if token)
