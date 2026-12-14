# -*- coding: utf-8 -*-


def format_user_number(value):
    """Plain number text for a display-unit value: no exponent, no trailing zeros."""
    text = u'{:.6f}'.format(value).rstrip(u'0').rstrip(u'.')
    return text if text not in (u'', u'-0') else u'0'
