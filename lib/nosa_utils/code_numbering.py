# -*- coding: utf-8 -*-
import re
from collections import defaultdict


def assign_sequential_codes(items, only_empty=False):
    """{key: code} for items [(key, prefix, suffix, current)] taken in the order given.

    With only_empty, a row that already has a code keeps it; new codes continue after the highest
    number already used under the same prefix and never repeat a code that is kept.
    """
    values = {}
    seq = defaultdict(int)
    kept = set()
    if only_empty:
        for key, prefix, suffix, current in items:
            if not current:
                continue
            values[key] = current
            kept.add(current)
            match = re.match(u'^' + re.escape(prefix or u'') + u'(\\d+)' + re.escape(suffix or u'') + u'$', current)
            if match:
                seq[prefix or u''] = max(seq[prefix or u''], int(match.group(1)))
    for key, prefix, suffix, current in items:
        if key in values:
            continue
        prefix = prefix or u''
        suffix = suffix or u''
        while True:
            seq[prefix] += 1
            code = u'{}{}{}'.format(prefix, seq[prefix], suffix)
            if code not in kept:
                break
        values[key] = code
        kept.add(code)
    return values


_CODE_SHAPE = re.compile(u'^[A-Za-z]{1,5}[-_ ]?\\d+[-_A-Za-z0-9]{0,4}$')


def looks_like_numbering(text):
    """True for an empty value or a short code such as P-12, PC03 or C4-X: safe to clear, never free text."""
    text = (text or u'').strip()
    return not text or bool(_CODE_SHAPE.match(text))


def highest_number(values, prefix, suffix=u''):
    """Highest N among values shaped prefix + N + suffix (0 when none)."""
    pattern = re.compile(u'^' + re.escape(prefix or u'') + u'(\\d+)' + re.escape(suffix or u'') + u'$')
    best = 0
    for value in values:
        match = pattern.match((value or u'').strip())
        if match:
            best = max(best, int(match.group(1)))
    return best
