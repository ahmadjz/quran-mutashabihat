import copy
import itertools
import json
from pathlib import Path
import subprocess
import sys

import pytest

from tools import dataset


ROOT = Path(__file__).resolve().parents[1]


def entry(ident, ayahs, *, status='verified', kind=None, locator=None):
    return {'id': ident, 'kind': kind or ('pair' if len(ayahs) == 2 else 'family'),
            'status': status,
            'sources': [{'id': 'book', 'type': 'book', 'ref': 'Book',
                         'locator': locator or ident}],
            'members': [{'ayah': ayah, 'ranges': [[1, 2]], 'source_ids': ['book'],
                         'diff': [[2, 2]], 'diff_source_ids': ['book'],
                         'diff_evidence': f'[{"book"}] {ident}: explicitly names word 2'}
                        for ayah in ayahs], 'note': f'Note {ident}'}


def test_lossless_pair_into_family_and_no_mutation():
    child = entry('child', ['2:11', '2:12'])
    target = entry('target', ['2:11', '2:12', '2:13'])
    child['members'][0].update(ranges=[[1, 1], [3, 3]], diff=[[3, 3]])
    original = copy.deepcopy([child, target])
    merged, report = dataset.merge_entries([child, target])
    assert [child, target] == original
    assert [e['id'] for e in merged] == ['target']
    member = merged[0]['members'][0]
    assert member['ranges'] == [[1, 3]] and member['diff'] == [[2, 3]]
    assert len(member['source_ids']) == len(member['diff_source_ids']) == 2
    assert all(text in member['diff_evidence'] for text in ('child:', 'target:'))
    assert all(text in merged[0]['note'] for text in ('Note child', 'Note target'))
    assert merged[0]['members'][2] == target['members'][2]
    assert report['removed_to_final'] == {'child': ['target']}
    assert report['before']['strict_subsets'] == 1
    assert report['after']['strict_subsets'] == 0
    assert report['source_aliases']
    assert dataset.merge_entries(merged)[0] == merged


@pytest.mark.parametrize('child_status,target_status',
                         [('candidate', 'verified'), ('verified', 'candidate')])
@pytest.mark.parametrize('equal', [False, True])
def test_mixed_status_skipped_in_both_directions(child_status, target_status, equal):
    child = entry('child', ['2:11', '2:12'], status=child_status)
    target = entry('target', ['2:11', '2:12'] if equal else ['2:11', '2:12', '2:13'],
                   status=target_status)
    merged, report = dataset.merge_entries([target, child])
    assert merged == [child, target]
    assert report['skips'][0]['reasons'] == ['mixed_status']
    dataset.validate_entries(merged)
    assert [e['id'] for e in merged if e['status'] == 'verified'] == [
        e['id'] for e in (child, target) if e['status'] == 'verified']


def test_candidates_merge_only_among_themselves(tmp_path):
    child = entry('child', ['2:11', '2:12'], status='candidate')
    target = entry('target', ['2:11', '2:12', '2:13'], status='candidate')
    merged, _ = dataset.merge_entries([child, target])
    assert len(merged) == 1 and merged[0]['status'] == 'candidate'
    dataset.build(merged, None, 8, tmp_path / 'dist', tmp_path / 'export')
    assert json.loads((tmp_path / 'dist/mutashabihat.json').read_text())['entries'] == []


@pytest.mark.parametrize('equal', [False, True])
def test_continuation_is_separate(equal):
    child = entry('child', ['2:11', '2:12'], kind='continuation')
    target = entry('target', ['2:11', '2:12'] if equal else ['2:11', '2:12', '2:13'])
    merged, report = dataset.merge_entries([child, target])
    assert merged == [child, target]
    assert report['skips'][0]['reasons'] == ['kind_mismatch']
    dataset.validate_entries(merged)


def test_equal_sets_retain_lexical_id_and_all_member_detail():
    a = entry('a-existing', ['2:11', '2:12'])
    b = entry('z-imported', ['2:11', '2:12'], kind='family')
    b['members'][0].update(ranges=[[1, 3]], diff=[[3, 3]])
    for inputs in ([a, b], [b, a]):
        merged, report = dataset.merge_entries(inputs)
        assert merged[0]['id'] == 'a-existing'
        assert merged[0]['members'][0]['diff'] == [[2, 3]]
        assert report['removed_to_final'] == {'z-imported': ['a-existing']}
        assert report['merges'][0]['relation'] == 'equal'


@pytest.mark.parametrize('equal', [False, True])
def test_strict_validator_blocks_unconsolidated_relationships(equal):
    a = entry('a', ['2:11', '2:12'])
    b = entry('b', ['2:11', '2:12'] if equal else ['2:11', '2:12', '2:13'])
    with pytest.raises(ValueError, match='Unmerged'):
        dataset.validate_entries([a, b])


def test_shuffled_diamond_preexisting_aliases_and_full_citation_identity():
    leaf = entry('leaf', ['2:11', '2:12'], locator='shared')
    left = entry('left', ['2:11', '2:12', '2:13'])
    right = entry('right', ['2:11', '2:12', '2:14'])
    top = entry('top', ['2:11', '2:12', '2:13', '2:14'])
    top['sources'].append({'id': 'book-old', 'type': 'book', 'ref': 'Book',
                           'locator': 'shared'})
    right['sources'][0].update(ref='Another edition', locator='shared')
    right['sources'][0]['id'] = 'book-old'
    for m in right['members']:
        m.update(source_ids=['book-old'], diff_source_ids=['book-old'],
                 diff_evidence='[book-old] right evidence')
    baseline = None
    for inputs in itertools.permutations([leaf, left, right, top]):
        actual = dataset.merge_entries(list(inputs))
        assert actual == baseline if baseline is not None else True
        baseline = actual
    merged, report = baseline
    assert len(merged) == 1
    sources = merged[0]['sources']
    assert len(sources) == 4
    assert next(s for s in sources if s['id'] == 'book-old')['locator'] == 'shared'
    other = next(s for s in sources if s['ref'] == 'Another edition')['id']
    member = merged[0]['members'][0]
    assert other in member['source_ids'] and other in member['diff_source_ids']
    assert f'[{other}] right evidence' in member['diff_evidence']
    assert member['diff_evidence'].count('leaf:') == 1
    assert set(report['removed_to_final']) == {'leaf', 'left', 'right'}
    assert dataset.merge_entries(merged)[0] == merged


def test_fanout_and_partial_overlap_reports():
    leaf = entry('leaf', ['2:11', '2:12'])
    left = entry('left', ['2:11', '2:12', '2:13'])
    right = entry('right', ['2:11', '2:12', '2:14'])
    merged, report = dataset.merge_entries([right, leaf, left])
    assert report['removed_to_final'] == {'leaf': ['left', 'right']}
    assert report['partial_overlaps_before'] == report['partial_overlaps_after']
    assert report['partial_overlaps_after'][0]['shared_ayahs'] == ['2:11', '2:12']
    assert all('Note leaf' in e['note'] for e in merged)


def test_identical_citations_remap_target_only_member_and_evidence():
    child = entry('child', ['2:11', '2:12'])
    target = entry('target', ['2:11', '2:12', '2:13'])
    target['sources'].append(dict(target['sources'][0], id='book-copy'))
    target['members'][2].update(source_ids=['book-copy'], diff_source_ids=['book-copy'],
                                diff_evidence='[book-copy] target-only evidence')
    merged, report = dataset.merge_entries([child, target])
    member = merged[0]['members'][2]
    assert member['source_ids'] == member['diff_source_ids'] == ['book']
    assert member['diff_evidence'] == '[book] target-only evidence'
    assert any(a['source_id'] == 'book-copy' and a['alias'] == 'book'
               for a in report['source_aliases'])


def test_merge_cli_staging_and_noop_report(tmp_path):
    data = tmp_path / 'data'; data.mkdir()
    (data / '002.json').write_text(json.dumps([
        entry('child', ['2:11', '2:12']), entry('target', ['2:11', '2:12', '2:13'])]))
    for name in ('first', 'noop'):
        report = tmp_path / f'{name}.json'
        result = subprocess.run([sys.executable, str(ROOT / 'tools/dataset.py'), 'merge',
                                 '--data', str(data), '--report', str(report)], capture_output=True)
        assert result.returncode == 0, result.stderr
        proof = json.loads(report.read_text())
        assert proof['after']['entries'] == 1
        assert bool(proof['removed_to_final']) == (name == 'first')
    assert len(dataset.load_entries(data)) == 1


def test_invalid_staging_does_not_write_data_or_report(tmp_path):
    data = tmp_path / 'data'; data.mkdir()
    row = entry('bad', ['2:11', '2:12'])
    row['members'][0]['ranges'] = [[999, 999]]
    source = data / '002.json'; source.write_text(json.dumps([row]))
    before = source.read_bytes()
    report = tmp_path / 'report.json'
    result = subprocess.run([sys.executable, str(ROOT / 'tools/dataset.py'), 'merge',
                             '--data', str(data), '--report', str(report)], capture_output=True)
    assert result.returncode != 0
    assert source.read_bytes() == before and not report.exists()


def test_sequential_imports_deduplicate_canonical_note_blocks():
    a = entry('a', ['2:11', '2:12'])
    b = entry('b', ['2:11', '2:12', '2:13'])
    a['note'], b['note'] = 'A', 'B'
    first, _ = dataset.merge_entries([a, b])
    a_again = copy.deepcopy(a)
    a_again.update(id='another-import', note='A\n\nC\n\nA')
    actual, _ = dataset.merge_entries([*first, a_again])
    assert actual[0]['note'] == 'A\n\nB\n\nC'
    assert dataset.merge_entries([a_again, *first])[0] == actual


def test_union_keeps_a_separated_gap_in_ranges_and_highlights():
    child = entry('child', ['2:11', '2:12'])
    target = entry('target', ['2:11', '2:12', '2:13'])
    for member in child['members']:
        member.update(ranges=[[4, 5]], diff=[[5, 5]])
    merged, _ = dataset.merge_entries([child, target])
    for member in merged[0]['members'][:2]:
        assert member['ranges'] == [[1, 2], [4, 5]]
        assert member['diff'] == [[2, 2], [5, 5]]
        assert 3 not in dataset.positions(member['ranges'])


def test_cross_file_survivor_keeps_id_and_original_owner_file(tmp_path):
    data = tmp_path / 'data'; data.mkdir()
    child = entry('a-child', ['3:2', '3:3'])
    target = entry('z-survivor', ['2:11', '3:2', '3:3'])
    (data / '002.json').write_text(json.dumps([target]))
    (data / '003.json').write_text(json.dumps([child]))
    result = subprocess.run([sys.executable, str(ROOT / 'tools/dataset.py'), 'merge',
                             '--data', str(data), '--report', str(tmp_path / 'report.json')],
                            capture_output=True)
    assert result.returncode == 0, result.stderr
    assert json.loads((data / '003.json').read_text()) == []
    assert [row['id'] for row in json.loads((data / '002.json').read_text())] == ['z-survivor']
    assert [row['id'] for row in dataset.load_entries(data)] == ['z-survivor']


def test_explanations_remap_and_deduplicate_on_every_fanout_survivor():
    child = entry('child', ['2:11', '2:12'])
    twin = copy.deepcopy(child)
    twin['id'] = 'twin'
    first = entry('first', ['2:11', '2:12', '2:13'])
    second = entry('second', ['2:11', '2:12', '2:14'])
    explanation = {'source_id': 'book', 'ayahs': ['2:11', '2:12'],
                   'quote': 'ويحتمل ذلك', 'summary': 'ذكر احتمالاً.'}
    child['explanations'] = [explanation]
    twin['explanations'] = [dict(explanation, ayahs=['2:12', '2:11']),
                            dict(explanation, summary='عرض احتمالاً آخر.')]
    merged, report = dataset.merge_entries([second, child, first, twin])
    assert report['removed_to_final']['child'] == ['first', 'second']
    for target in merged:
        alias = next(s['id'] for s in target['sources'] if s['locator'] == 'child')
        assert target['explanations'] == [
            dict(explanation, source_id=alias),
            dict(explanation, source_id=alias, summary='عرض احتمالاً آخر.')]
    assert dataset.merge_entries(merged)[0] == merged


@pytest.mark.parametrize('change', [
    {'source_id': 'unknown'}, {'ayahs': ['2:13']}, {'ayahs': ['2:11', '2:11']},
    {'quote': '  '}, {'summary': '\n'},
])
def test_explanation_requires_book_citation_scope_and_nonblank_text(change):
    row = entry('test', ['2:11', '2:12', '2:13'])
    row['sources'].append(dict(row['sources'][0], id='another'))
    row['members'][2]['source_ids'] = ['another']
    row['explanations'] = [dict({'source_id': 'book', 'ayahs': ['2:11', '2:12'],
                                 'quote': 'نص', 'summary': 'ملخص'}, **change)]
    with pytest.raises(ValueError):
        dataset.validate_entries([row])
