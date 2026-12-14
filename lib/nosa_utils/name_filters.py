# -*- coding: utf-8 -*-


def name_filters_match(family, type_name, family_filter, type_filter):
    """The family filter looks at the family name only, the type filter at the type name only."""
    if family_filter and family_filter not in family:
        return False
    if type_filter and type_filter not in type_name:
        return False
    return True
