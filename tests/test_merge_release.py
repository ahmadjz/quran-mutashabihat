import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def authoring():
    return {e['id']: e for p in (ROOT / 'data').glob('*.json') for e in json.loads(p.read_text())}


def test_release_8_counts_and_retired_ids_have_all_final_targets():
    entries = authoring()
    assert len(entries) == 546
    report = json.loads((ROOT / 'reports/merge-release-8.json').read_text())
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


def test_three_owner_examples_final_ranges_and_highlights():
    entries = authoring()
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
