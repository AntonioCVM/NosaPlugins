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


_CODE_SHAPE = re.compile(u'^[A-Za-z]{1,12}(?:[-_.][A-Za-z]{1,4})?[-_ .]?\\d+(?:[-_.][A-Za-z0-9]{1,6}|[A-Za-z]{0,2})$')


def looks_like_numbering(text, prefix_suffix_pairs=()):
    """True for an empty value, a code of the configured prefix+number+suffix, or a short code like P-12 or C4-X; never free text."""
    text = (text or u'').strip()
    if not text or _CODE_SHAPE.match(text):
        return True
    for prefix, suffix in prefix_suffix_pairs:
        if re.match(u'^' + re.escape(prefix or u'') + u'\\d+' + re.escape(suffix or u'') + u'$', text):
            return True
    return False


def highest_number(values, prefix, suffix=u''):
    """Highest N among values shaped prefix + N + suffix (0 when none)."""
    pattern = re.compile(u'^' + re.escape(prefix or u'') + u'(\\d+)' + re.escape(suffix or u'') + u'$')
    best = 0
    for value in values:
        match = pattern.match((value or u'').strip())
        if match:
            best = max(best, int(match.group(1)))
    return best
