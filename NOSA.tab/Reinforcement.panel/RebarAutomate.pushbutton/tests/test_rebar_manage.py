# -*- coding: utf-8 -*-
"""Phase 11: layer groups, issue log and identical members (no Revit)."""
from __future__ import absolute_import, division, print_function, unicode_literals
import math
import os
import sys

_ext = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', 'lib'))
if _ext not in sys.path:
    sys.path.insert(0, _ext)
_lib = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'lib'))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

import rebar_manage as rm  # noqa: E402


def test_layer_groups():
    assert rm.layer_groups(u'bottom_x', u'B1') == set([u'B1'])
    assert rm.layer_groups(u'trimmer_bottom', u'B2') == set([u'B2', u'OPENING'])
    assert rm.layer_groups(u'corner_ubar', u'') == set([u'UBAR'])
    assert rm.layer_groups(u'dowel', u'') == set([u'STARTER'])
    assert rm.layer_groups(u'starter_link', u'') == set([u'STARTER', u'LINK'])
    assert u'N1' in rm.layer_groups(u'vertical', u'N1')


def test_marks():
    assert rm.parse_marks(u'01, 3;05  S1-02') == [u'01', u'3', u'05', u'S1-02']
    assert rm.mark_matches(u'01', [u'1']) and rm.mark_matches(u'S1-01', [u'01'])
    assert rm.mark_matches(u's1-01', [u'S1-01']) and not rm.mark_matches(u'02', [u'01'])
    assert not rm.mark_matches(u'', [u'01'])
    assert rm.layer_groups(u'closure_x', u'B1') == set([u'B1', u'UBAR'])


def test_revisions_and_changes():
    assert rm.next_revision(u'') == u'A' and rm.next_revision(u'A') == u'B'
    assert rm.next_revision(u'Z') == u'AA' and rm.next_revision(u'AZ') == u'BA'
    before = {u'01': [20, 16, 4200.0], u'02': [10, 12, 3000.0]}
    after = {u'01': [22, 16, 4200.0], u'03': [4, 20, 1500.0]}
    changes = rm.snapshot_changes(before, after)
    assert changes == [u'01 number 20 -> 22', u'02 removed', u'03 added (4 H20 x 1500)']
    text = rm.history_text([{'revision': u'A', 'status': u'P', 'date': u'2026-10-18', 'bars': before},
                            {'revision': u'B', 'status': u'C', 'date': u'2026-10-19', 'bars': after,
                             'changes': changes}])
    assert text.splitlines()[0].startswith(u'B C 2026-10-19 - 2 mark(s): 01 number')
    assert rm.history_text([]) == u'Not issued yet.'


def test_same_member():
    assert rm.same_member((5, (6000.0, 300.0, 600.0)), (5, (6001.0, 300.0, 600.0)))
    assert not rm.same_member((5, (6000.0, 300.0, 600.0)), (6, (6000.0, 300.0, 600.0)))
    assert not rm.same_member((5, (6000.0, 300.0, 600.0)), (5, (6100.0, 300.0, 600.0)))


def test_compare_revisions_sizes_totals_and_changes():
    a = {'bars': {'01': [10, 16, 2000], '02': [4, 10, 1000]}, 'revision': 'A', 'date': '2026-01-01'}
    b = {'bars': {'01': [12, 16, 2000], '03': [2, 20, 1500]}, 'revision': 'B', 'date': '2026-02-01'}
    cmp = rm.compare_revisions([a, b], 'A', 'B')
    assert cmp['changes'] == ['01 number 10 -> 12', '02 removed', '03 added (2 H20 x 1500)'], cmp['changes']
    sizes = dict((s, (ra, rb)) for s, ra, rb in cmp['sizes'])
    assert sizes[16][0][0] == 10 and sizes[16][1][0] == 12 and sizes[10][1][0] == 0 and sizes[20][0][0] == 0
    assert abs(sizes[16][0][2] - 10 * 256 / 162.2 * 2.0) < 1e-6          # 10 bars H16 x 2 m
    assert cmp['total_a'][0] == 14 and cmp['total_b'][0] == 14
    assert rm.compare_revisions([a, b], 'A', 'Z') is None
    odd = {'bars': {'01': [10, 16, 2000.0], '09': None, '10': [4, 12]}, 'revision': 'C'}
    same = rm.compare_revisions([a, dict(a, bars={'01': [10, 16, 2000.3], '02': [4, 10, 1000]}, revision='B')], 'A', 'B')
    assert same['changes'] == [], same['changes']
    row = rm.size_table(odd['bars'])[16]
    assert row[0] == 10 and abs(row[1] - 20.0) < 1e-9 and len(rm.size_table(odd['bars'])) == 1
    assert rm.revisions_of([a, a, b]) == ['A', 'B']
    assert rm.revisions_of([a, b]) == ['A', 'B']
    text = rm.comparison_markdown('4501', cmp)
    assert '| H16 | 10 | 12 | +2 |' in text and '| Total | 14 | 14 | +0 |' in text and 'revision A to B' in text


def test_partition_matching():
    assert rm.partition_matches('S1', ['s1']) and rm.partition_matches(' c2-f ', ['C2-F'])
    assert rm.partition_matches('S12', ['S1*']) and not rm.partition_matches('S12', ['S1'])
    assert not rm.partition_matches('', ['S1', '*']) and rm.partition_matches('S1', ['*'])
    assert rm.parse_partitions('Pile Cap 1; S1*, C2\nW 3') == ['Pile Cap 1', 'S1*', 'C2', 'W 3']


def test_clash_summary_counts_and_orders_shifts_first():
    rows = [{'rule': 'R3', 'beam': 'B1', 'layer': 'top', 'mark': '02', 'y_mm': 40.0, 'supports': ['C1']},
            {'rule': 'R1', 'beam': 'B1', 'layer': 'bottom', 'mark': '01', 'y_mm': -60.0, 'shift_mm': -25.0,
             'supports': ['C1', 'C2']}]
    text = rm.clash_summary(rows)
    lines = text.split('\n')
    assert lines[0].startswith('2 bar(s) clash') and '1 can be shifted, 1 need review' in lines[0]
    assert 'shift -25 mm' in lines[2] and 'C1, C2' in lines[2] and 'review by hand' in lines[3]
    assert '... and 1 more.' in rm.clash_summary(rows, limit=1)


def test_compare_prints_finds_changed_new_and_same():
    stored = {'10': [5, 0, 0, 0, 300, 300, 3000], '11': [5, 0, 0, 0, 300, 300, 3000]}
    current = {'10': [5, 0, 0, 0, 300.4, 300, 3000], '11': [5, 0, 0, 0, 300, 300, 3500], '12': [5, 1, 1, 1]}
    out = rm.compare_prints(stored, current)
    assert out == {'changed': ['11'], 'new': ['12'], 'same': 1}, out
    assert rm.compare_prints(stored, {'10': [5, 0, 0]})['changed'] == ['10']       # a different shape of print
    assert sorted(rm.regenerated_hosts({1: {10, 11}, 2: {20}}, {1: {10, 11}, 2: {21}, 3: {30}})) == [2, 3]


def test_required_steel_parse_check_and_report():
    rows, problems = rm.parse_required('member,layer,as\n10,bottom,1000\nB1,top,800\nX,foo,5\nC2,any,abc\nD,top,1,200\n'
                                       '"E, 2",top,10\nF,top,nan\n')
    assert rows == [('10', 'bottom', 1000.0), ('B1', 'top', 800.0), ('E, 2', 'top', 10.0)], rows
    assert len(problems) == 4 and 'foo' in problems[0] and 'abc' in problems[1] and '4 cell' in problems[2], problems
    assert rm.parse_required('a;top;1,5')[0] == [('a', 'top', 1.5)]
    assert rm.parse_required('\ufeffmember;layer;as\n7;bottom;1200,5')[0] == [('7', 'bottom', 1200.5)]
    assert rm.parse_required('\n\nmember;layer;as\n7;top;5')[0] == [('7', 'top', 5.0)]
    assert abs(rm.bar_area_mm2(16, 5) - 5 * math.pi * 64) < 1e-9
    slab = {'bottom_x': 800.0, 'bottom_y': 600.0, 'bottom': 100.0, 'top_x': 300.0, 'stirrup': 5000.0, 'dowel': 70.0,
            'vertical': 40.0}
    assert rm.layer_steel(slab, 'bottom') == 900.0 and rm.layer_steel(slab, 'bottom_y') == 600.0       # not x + y
    assert rm.layer_steel(slab, 'any') == 800.0 + 600.0 + 100.0 + 300.0 + 40.0                          # no links, no dowels
    provided = {'10': {'bottom': 1005.0}, 'B1': {}, 'Z': None, 'S': slab, 'M': 'AMBIGUOUS'}
    res = rm.check_required([('10', 'bottom', 1000.0), ('10', 'any', 2000.0), ('B1', 'top', 800.0), ('Y', 'top', 5.0),
                             ('Z', 'top', 5.0), ('M', 'top', 5.0), ('B1', 'top', 0.0)], provided)
    assert [r['status'] for r in res] == ['OK', 'SHORT', 'NO BARS', 'NOT FOUND', 'NOT FOUND', 'AMBIGUOUS', 'OK'], res
    text = rm.required_markdown(res + [{'member': 'a|b_c', 'layer': 'top', 'required': 1.0, 'provided': 0.0, 'status': 'SHORT'}])
    assert text.index('SHORT') < text.index('NO BARS') < text.index('AMBIGUOUS') < text.index('NOT FOUND') < text.index('| OK |')
    assert 'a\\|b\\_c' in text


def test_cage_names_never_repeat():
    assert rm.cage_name('B1', []) == 'Cage B1'
    assert rm.cage_name('B1', ['Cage B1']) == 'Cage B1 (2)'
    assert rm.cage_name('B1', ['cage b1', 'Cage B1 (2)']) == 'Cage B1 (3)'
    assert rm.cage_name(1521840, ['Cage B1']) == 'Cage 1521840'
    assert rm.cage_name('B:1|{x}', []) == 'Cage B1x'


def test_parameter_filter_and_value_matching():
    assert rm.parse_parameter_filter(u'Comments = a!=b') == (u'Comments', False, u'a!=b')
    assert rm.parse_parameter_filter(u'Comments != a=b') == (u'Comments', True, u'a=b')
    assert rm.parse_parameter_filter(u'= x') is None
    assert rm.parse_parameter_filter(' Partition = S1* ') == ('Partition', False, 'S1*')
    assert rm.parse_parameter_filter('NOSA_Rebar_Layer != stirrup') == ('NOSA_Rebar_Layer', True, 'stirrup')
    assert rm.parse_parameter_filter('no filter') is None and rm.parse_parameter_filter('= x') is None
    assert rm.parse_parameter_filter('Comments =') == ('Comments', False, '')
    assert rm.value_matches('S10', 's1*') and not rm.value_matches('B1', 'S1*')
    assert rm.value_matches('Top', 'top') and rm.value_matches('x', '*') and not rm.value_matches('', '*')


if __name__ == '__main__':
    test_layer_groups()
    test_marks()
    test_revisions_and_changes()
    test_same_member()
    test_partition_matching()
    test_required_steel_parse_check_and_report()
    test_cage_names_never_repeat()
    test_parameter_filter_and_value_matching()
    test_compare_prints_finds_changed_new_and_same()
    test_clash_summary_counts_and_orders_shifts_first()
    test_compare_revisions_sizes_totals_and_changes()
    print('test_rebar_manage: OK')
