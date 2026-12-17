# -*- coding: utf-8 -*-


def format_user_number(value):
    """Plain number text for a display-unit value: no exponent, no trailing zeros."""
    text = u'{:.6f}'.format(value).rstrip(u'0').rstrip(u'.')
    return text if text not in (u'', u'-0') else u'0'


_LEADING_NUMBER = None


def parse_user_number(text):
    """Float from text typed by a user: ignores a trailing unit ('300 mm'), reads '1.234,5' and '1,234.5'. None if no number."""
    import re
    global _LEADING_NUMBER
    if _LEADING_NUMBER is None:
        _LEADING_NUMBER = re.compile(u'^\\s*([-+]?[\\d.,]*\\d)')
    match = _LEADING_NUMBER.match(u'{}'.format(text) if text is not None else u'')
    if not match:
        return None
    digits = match.group(1)
    if u'.' in digits and u',' in digits:
        decimal = u'.' if digits.rfind(u'.') > digits.rfind(u',') else u','
        thousands = u',' if decimal == u'.' else u'.'
        digits = digits.replace(thousands, u'').replace(decimal, u'.')
    else:
        for sep in (u'.', u','):
            if digits.count(sep) > 1:
                digits = digits.replace(sep, u'')
        digits = digits.replace(u',', u'.')
    try:
        return float(digits)
    except ValueError:
        return None


_YES = (u'yes', u'true', u'si', u'sí', u'y', u'1')
_NO = (u'no', u'false', u'n', u'0')


def parse_int_text(text):
    """Int from a cell: yes/no words give 1/0, a whole number is kept, '1.5' is refused (None)."""
    clean = (u'{}'.format(text) if text is not None else u'').strip().lower()
    if clean in _YES:
        return 1
    if clean in _NO:
        return 0
    number = parse_user_number(clean)
    if number is None or number != int(number):
        return None
    return int(number)
