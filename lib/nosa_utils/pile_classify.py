# -*- coding: utf-8 -*-
"""One name-based pile / pile-cap classifier for every NOSA tool."""
import re

_CAP_WORDS = (u'cap', u'slab', u'raft', u'foundation', u'zapat', u'encepado')
_PILE_WORDS = (u'pile', u'piling', u'pilote', u'micropil', u'pilotis')
_TOKEN = re.compile(r'[^\W_]+', re.UNICODE)


def _lower(text):
    return (text or u'').lower()


def is_pilecap_name(text):
    """True for pile-cap names; 'enc' counts only as a whole word (not 'reference', 'fence')."""
    low = _lower(text)
    if any(w in low for w in _CAP_WORDS):
        return True
    return u'enc' in _TOKEN.findall(low)


def is_pile_name(text):
    """True for pile names; 'Pile Cap' / 'encepado de pilotes' are not piles, 'Pile Foundation' is."""
    low = _lower(text)
    if u'cap' in low or u'encepado' in low or u'enc' in _TOKEN.findall(low):
        return False
    return any(w in low for w in _PILE_WORDS)
