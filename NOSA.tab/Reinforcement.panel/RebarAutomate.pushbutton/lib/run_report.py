# -*- coding: utf-8 -*-
"""A run log read as a report: the summary lines, then the issues grouped by message with every element they name."""
from __future__ import absolute_import, print_function, unicode_literals

import re

_ISSUES_HEADER = re.compile(r'^\d+ issue\(s\):$')
_IDS = re.compile(r'(?<![\d.])(\d{5,9})(?![\d.]|\s?mm)')
_LEAD = re.compile(r'^((?:[A-Z][A-Za-z]+ )*(?:[A-Z][A-Za-z]+ )?)\d{5,9}\s*:\s*')


def _split_issue(line):
    """('Footing 123: no H16 bar type', ...) -> (the message without its element, [123])."""
    ids = [int(m) for m in _IDS.findall(line)]
    match = _LEAD.match(line)
    message = line[match.end():] if match else line
    others = _IDS.findall(message)
    for other in others:                      # ids inside the message are replaced, so equal messages group
        message = message.replace(other, u'#')
    return message.strip(), ids


def group_log(text):
    """{'summary': [line], 'groups': [{'message', 'ids', 'count'}]}, the groups largest first."""
    lines = [l.rstrip() for l in (text or u'').splitlines()]
    summary, issues, in_issues = [], [], False
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        if _ISSUES_HEADER.match(line.strip()):
            in_issues = True
            continue
        if in_issues:
            issues.append(line.strip())
        elif any(not l.strip() for l in lines[:i]) and summary:
            issues.append(line.strip())          # after the first blank line, with no header: still the notes
        else:
            summary.append(line.strip())
    order, groups = [], {}
    for line in issues:
        message, ids = _split_issue(line)
        group = groups.get(message)
        if group is None:
            group = groups[message] = {'message': message, 'ids': [], 'count': 0}
            order.append(message)
        group['count'] += 1
        for i in ids:
            if i not in group['ids']:
                group['ids'].append(i)
    ranked = sorted(order, key=lambda m: -groups[m]['count'])
    return {'summary': summary, 'groups': [groups[m] for m in ranked]}


def markdown(report, link):
    """The report as markdown; link(id) gives an element's clickable form."""
    out = [u'### Run report', u'']
    out.extend(u'- ' + s for s in report['summary'])
    if report['groups']:
        total = sum(g['count'] for g in report['groups'])
        out.extend([u'', u'### {} issue(s), {} kind(s)'.format(total, len(report['groups'])), u'',
                    u'| Issue | Times | Elements |', u'|---|---|---|'])
        for g in report['groups']:
            elements = u' '.join(link(i) for i in g['ids'][:30])
            if len(g['ids']) > 30:
                elements += u' … and {} more'.format(len(g['ids']) - 30)
            out.append(u'| {} | {} | {} |'.format(g['message'].replace(u'|', u'/'), g['count'], elements))
    else:
        out.extend([u'', u'No issues reported.'])
    return u'\n'.join(out)
