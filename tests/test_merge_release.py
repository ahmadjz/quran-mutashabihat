import copy
import re

import pytest

from tools import dataset



def authoring(snapshot):
    return {e['id']: e for e in snapshot['after']}


def test_release_8_counts_and_retired_ids_have_all_final_targets(release8_snapshot):
    entries = authoring(release8_snapshot)
    assert len(entries) == 546
    assert sum(len(e['members']) for e in entries.values()) == 1721
    assert sum('diff' in m for e in entries.values() for m in e['members']) == 1230
    report = release8_snapshot['report']
    assert report['before']['entries'] == 701
    assert report['before']['strict_subsets'] == 184
    assert report['after']['entries'] == 546
    assert report['after']['strict_subsets'] == report['after']['identical_sets'] == 0
    assert len(report['partial_overlaps_before']) == 51
    assert len(report['partial_overlaps_after']) == 34
    assert len(report['removed_to_final']) == 155
    for child, targets in report['removed_to_final'].items():
        assert child not in entries and targets
        assert all(target in entries for target in targets)


def test_three_owner_examples_final_ranges_and_highlights(release8_snapshot):
    entries = authoring(release8_snapshot)
    expected = {
        'burhan-baqarah-slaughter-conjunction': {
            '2:49': ([[1, 12]], [[2, 2], [9, 9]]),
            '7:141': ([[1, 12]], [[2, 2], [9, 9]]),
            '14:6': ([[14, 20]], [[17, 17]])},
        'durra-baqarah-dedicated-offering': {
            '2:173': ([[9, 25]], [[10, 12], [19, 23]]),
            '5:3': ([[8, 11]], [[9, 11]]),
            '6:145': ([[26, 39]], [[27, 29], [36, 37]]),
            '16:115': ([[9, 22]], [[10, 12], [19, 20]])},
        'burhan-baqarah-fathers-found': {
            '2:170': ([[1, 22]], [[12, 12], [19, 19]]),
            '5:104': ([[13, 24]], [[14, 14], [21, 21]]),
            '31:21': ([[1, 14]], [[12, 12]])},
    }
    for ident, members in expected.items():
        assert {m['ayah']: (m['ranges'], m['diff']) for m in entries[ident]['members']} == members


def assert_retired_contributions_preserved(snapshot):
    before = {e['id']: e for e in snapshot['before']}
    after = authoring(snapshot)
    cells = lambda ranges: {w for lo, hi in ranges for w in range(lo, hi + 1)}
    citation = lambda s: tuple(s[k] for k in ('type', 'ref', 'locator'))
    for child_id, targets in snapshot['report']['removed_to_final'].items():
        child = before[child_id]
        for target_id in targets:
            target = after[target_id]
            old_sources = {s['id']: citation(s) for s in child['sources']}
            new_sources = {s['id']: citation(s) for s in target['sources']}
            assert set(old_sources.values()) <= set(new_sources.values()), (child_id, target_id)
            aliases = {old: next(new for new, identity in new_sources.items() if identity == value)
                       for old, value in old_sources.items()}
            assert set(child.get('note', '').split('\n\n')) - {''} <= set(target.get('note', '').split('\n\n'))
            members = {m['ayah']: m for m in target['members']}
            for old in child['members']:
                new = members[old['ayah']]
                assert cells(old['ranges']) <= cells(new['ranges']), (child_id, target_id, old['ayah'])
                assert {old_sources[s] for s in old['source_ids']} <= {new_sources[s] for s in new['source_ids']}
                if 'diff' not in old:
                    continue
                assert cells(old['diff']) <= cells(new.get('diff', []))
                assert {old_sources[s] for s in old['diff_source_ids']} <= {
                    new_sources[s] for s in new.get('diff_source_ids', [])}
                def remap(match):
                    labels = match[1].split(',')
                    return '[' + ','.join(sorted({aliases[s] for s in labels})) + ']' if all(
                        s in aliases for s in labels) else match[0]
                for block in old['diff_evidence'].split('\n\n'):
                    assert re.sub(r'\[([a-z0-9,-]+)\]', remap, block) in new.get('diff_evidence', '')


def test_every_retired_contribution_is_preserved_in_every_final_target(release8_snapshot):
    assert len(release8_snapshot['before']) == 701
    merged, report = dataset.merge_entries(release8_snapshot['before'])
    assert report['removed_to_final'] == release8_snapshot['report']['removed_to_final']
    assert len(merged) == 546
    assert_retired_contributions_preserved(dict(release8_snapshot, after=merged, report=report))


@pytest.mark.parametrize('damage', ['ranges', 'diff', 'sources', 'diff_evidence', 'note'])
def test_exhaustive_preservation_proof_detects_loss(release8_snapshot, damage):
    snapshot = copy.deepcopy(release8_snapshot)
    child = next(e for e in snapshot['before'] if e['id'] in snapshot['report']['removed_to_final']
                 and e.get('note') and any('diff' in m for m in e['members']))
    target_id = snapshot['report']['removed_to_final'][child['id']][0]
    target = authoring(snapshot)[target_id]
    if damage == 'sources':
        target['sources'] = []
    elif damage == 'note':
        target['note'] = ''
    else:
        ayah = next(m['ayah'] for m in child['members'] if 'diff' in m)
        member = next(m for m in target['members'] if m['ayah'] == ayah)
        member[damage] = '' if damage == 'diff_evidence' else []
    with pytest.raises(AssertionError):
        assert_retired_contributions_preserved(snapshot)
