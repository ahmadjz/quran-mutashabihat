import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys

from jsonschema import Draft202012Validator
import pytest
from tools import dataset, tanzil


ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ['entry_id', 'kind', 'surah', 'ayah', 'ayah_text_uthmani',
           'ayah_text_plain', 'similar_words', 'differing_words', 'sources',
           'note', 'word_ranges', 'diff_ranges', 'text_source', 'explanations']
ATTRIBUTION = ('Quran text: Tanzil Uthmani 1.1 / Simple Clean 1.1, tanzil.net, '
               'CC BY 3.0, unchanged; see LICENSE-TANZIL.txt')


def rows(path):
    raw = path.read_bytes()
    assert raw.startswith(b'\xef\xbb\xbf')
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig'), newline=''))
    assert reader.fieldnames == COLUMNS
    result = list(reader)
    assert all(None not in row and None not in row.values() for row in result)
    return result


@pytest.fixture(scope='module')
def release(tmp_path_factory):
    path = tmp_path_factory.mktemp('release')
    corpus = tanzil.load()
    entries = dataset.load_entries(ROOT / 'data')
    dataset.build(entries, None, 8, path / 'dist', path / 'export')
    return path, [e for e in entries if e['status'] == 'verified'], corpus


def test_default_validation_and_optional_crosscheck(tmp_path):
    entries = dataset.load_entries(ROOT / 'data')
    assert entries
    result = subprocess.run([sys.executable, str(ROOT / 'tools/dataset.py'), 'validate'],
                            capture_output=True)
    assert result.returncode == 0, result.stderr
    with pytest.raises(ValueError, match='Missing word table'):
        dataset.validate_entries(entries, tmp_path / 'absent.db')


def test_every_entry_and_member_in_both_outputs(release):
    path, entries, corpus = release
    app = json.loads((path / 'dist/mutashabihat.json').read_text())
    portable = json.loads((path / 'export/mutashabihat.json').read_text())
    schema = json.loads((path / 'export/schema.json').read_text())
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(portable)
    assert portable['schema'] == 'mutashabihat-portable-v2'
    assert portable['version'] == app['version'] == 8
    assert portable['tanzil'] == corpus.provenance
    assert app['entries'] == sorted(entries, key=lambda e: e['id'])
    assert len(portable['entries']) == len(entries)
    sheet = {(r['entry_id'], f"{r['surah']}:{r['ayah']}"): r
             for r in rows(path / 'export/mutashabihat.csv')}
    assert len(sheet) == sum(len(e['members']) for e in entries)
    assert sum(bool(row['differing_words']) for row in sheet.values()) == sum(
        'diff' in m for e in entries for m in e['members'])
    originals = {e['id']: e for e in entries}
    for entry in portable['entries']:
        original = originals[entry['id']]
        assert {k: v for k, v in entry.items() if k != 'members'} == {
            k: v for k, v in original.items() if k != 'members'}
        assert len(entry['members']) == len(original['members'])
        for member, old in zip(entry['members'], original['members']):
            assert {k: member[k] for k in old} == old
            ayah = member['ayah']
            row = sheet.pop((entry['id'], ayah))
            assert row['kind'] == entry['kind']
            assert member['ayah_text_uthmani'] == row['ayah_text_uthmani'] == corpus.uthmani[ayah]
            assert member['ayah_text_plain'] == row['ayah_text_plain'] == corpus.plain[ayah]
            for ranges_key, words_key, csv_key in [('ranges', 'passage_words', 'similar_words'),
                                                   ('diff', 'differing_words', 'differing_words')]:
                if ranges_key not in old:
                    assert words_key not in member and row[csv_key] == ''
                    continue
                expected = [{'id': f'{ayah}:{w}', 'word': w, 'tokens': list(corpus.cells[ayah][w])}
                            for lo, hi in old[ranges_key] for w in range(lo, hi + 1)]
                assert member[words_key] == expected
                phrase = ' … '.join(' '.join(t for w in range(lo, hi + 1)
                                             for t in corpus.cells[ayah][w])
                                    for lo, hi in old[ranges_key])
                assert row[csv_key] == phrase
            assert row['word_ranges'] == ';'.join(f'{a}-{b}' for a, b in old['ranges'])
            assert row['diff_ranges'] == ';'.join(f'{a}-{b}' for a, b in old.get('diff', []))
            assert row['note'] == entry.get('note', '')
            support = set(old['source_ids']) | set(old.get('diff_source_ids', []))
            expected_sources = [s for s in entry['sources'] if s['id'] in support]
            assert len(row['sources'].split(' | ')) == len(expected_sources)
            for source in expected_sources:
                if '-' in source['id']:
                    assert source['ref'] in row['sources']
                    assert source['id'] not in row['sources']
            for source in expected_sources:
                assert source['locator'] in row['sources']
            assert 'tanzil.net' in row['text_source'] and 'CC BY 3.0' in row['text_source']
    assert not sheet
    license_text = (path / 'export/LICENSE-TANZIL.txt').read_text()
    assert all(p['notice'] in license_text for p in corpus.provenance.values())


def test_per_surah_tables_cover_combined_exactly(release):
    path, entries, _ = release
    combined = rows(path / 'export/mutashabihat.csv')
    owners = {e['id']: min(int(m['ayah'].split(':')[0]) for m in e['members']) for e in entries}
    files = sorted((path / 'export/csv').glob('*.csv'))
    tables = {}
    parts = []
    for file in files:
        owner = int(file.stem.split('-', 1)[0])
        tables.setdefault(owner, set()).add(file.name)
        assert file.stat().st_size < 512_000, f'{file}: {file.stat().st_size} bytes'
        part = rows(file)
        assert part and all(owners[row['entry_id']] == owner for row in part)
        parts.extend(part)
    assert set(tables) == set(owners.values())
    for owner, names in tables.items():
        if len(names) == 1:
            assert names == {f'{owner:03}.csv'}
        else:
            assert names == {f'{owner:03}-{index:02}.csv' for index in range(1, len(names) + 1)}
    key = lambda r: (r['entry_id'], int(r['surah']), int(r['ayah']))
    def rows_without_file_specific_notices(part):
        return [{**row, 'text_source': row['text_source'].split('\n\n', 1)[0]}
                for row in part]
    assert sorted(rows_without_file_specific_notices(parts), key=key) == sorted(
        rows_without_file_specific_notices(combined), key=key)


def test_every_csv_embeds_both_unchanged_notices_in_first_data_row(release):
    path, _, corpus = release
    notices = '\n'.join(corpus.provenance[key]['notice'] for key in ('uthmani', 'plain'))
    files = sorted((path / 'export').rglob('*.csv'))
    assert files
    for file in files:
        parsed = rows(file)
        assert parsed[0]['text_source'] == ATTRIBUTION + '\n\n' + notices + 'See LICENSE-TANZIL.txt.', file
        for key in ('uthmani', 'plain'):
            assert corpus.provenance[key]['notice'] in parsed[0]['text_source'], file
        assert all(row['text_source'] == ATTRIBUTION for row in parsed[1:]), file


@pytest.fixture
def slaughter_comparison(release8_snapshot):
    return copy.deepcopy(next(e for e in release8_snapshot['after']
                              if e['id'] == 'burhan-baqarah-slaughter-conjunction'))


def test_build_rejects_app_payload_over_schema_one_limit(slaughter_comparison, tmp_path):
    entry = slaughter_comparison
    entry['explanations'] = [{'source_id': 'burhan', 'ayahs': ['2:49', '14:6'],
                              'quote': 'a' * 10_000_001, 'summary': 'تفسير موجز.'}]
    with pytest.raises(ValueError, match='App payload exceeds the schema-1 reader limit'):
        dataset.build([entry], None, 10, tmp_path / 'dist', tmp_path / 'export')
    assert not (tmp_path / 'dist').exists()
    assert not (tmp_path / 'export').exists()


def test_app_bytes_match_reviewed_release_8(tmp_path, release8_snapshot):
    dataset.build(release8_snapshot['after'], None, 8, tmp_path / 'dist', tmp_path / 'export')
    assert len(list((tmp_path / 'export').rglob('*.csv'))) == 99
    for name, size, digest in [
        ('mutashabihat.json', 1411683, '44ac81e5f331afc94af175ef7366b978cb99c227f283a57815a002ce17677356'),
        ('version.json', 154, '90a034e6fccffa743505dfca9fbbd95b1b422ae29a73b24d8d076b2b543e798f'),
    ]:
        raw = (tmp_path / 'dist' / name).read_bytes()
        assert len(raw) == size and hashlib.sha256(raw).hexdigest() == digest


def test_deterministic_exports_and_no_entry_mutation(release, tmp_path):
    path, entries, _ = release
    before = copy.deepcopy(entries)
    dataset.build(list(reversed(entries)), None, 8, tmp_path / 'dist', tmp_path / 'export')
    assert entries == before
    expected = {p.relative_to(path / 'export'): p.read_bytes()
                for p in (path / 'export').rglob('*') if p.is_file()}
    actual = {p.relative_to(tmp_path / 'export'): p.read_bytes()
              for p in (tmp_path / 'export').rglob('*') if p.is_file()}
    assert actual == expected


def test_csv_roundtrip_disjoint_ranges_and_candidates(release, tmp_path):
    _, entries, _ = release
    entry = copy.deepcopy(next(e for e in entries if e['id'] == 'burhan-fajr-trial'))
    entry['note'] = 'عربي، "quoted", comma\nsecond line'
    entry['members'][0]['ranges'] = [[1, 2], [4, 4]]
    candidate = copy.deepcopy(entry)
    candidate.update(id='candidate', status='candidate')
    dataset.build([candidate, entry], None, 8, tmp_path / 'dist', tmp_path / 'export')
    result = rows(tmp_path / 'export/mutashabihat.csv')
    assert len(result) == 2 and all(r['entry_id'] == entry['id'] for r in result)
    assert all(r['note'] == entry['note'] for r in result)
    assert result[0]['similar_words'] == 'فَأَمَّا ٱلْإِنسَـٰنُ … مَا'
    assert result[0]['differing_words'] == 'ٱلْإِنسَـٰنُ'
    assert result[0]['word_ranges'] == '1-2;4-4'
    assert result[1]['differing_words'] == result[1]['diff_ranges'] == ''
    for folder in ('dist', 'export'):
        assert 'candidate' not in (tmp_path / folder / 'mutashabihat.json').read_text()


def test_clean_build_without_qul(release, tmp_path):
    path, _, _ = release
    checkout = tmp_path / 'checkout'
    for name in ('tools', 'data', 'third_party'):
        shutil.copytree(ROOT / name, checkout / name, ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(ROOT / 'schema.json', checkout / 'schema.json')
    (checkout / 'export').mkdir()
    shutil.copyfile(ROOT / 'export/schema.json', checkout / 'export/schema.json')
    assert not list(checkout.rglob('*.db'))
    for args in (['validate'], ['build', '--version', '8']):
        result = subprocess.run([sys.executable, 'tools/dataset.py', *args], cwd=checkout,
                                capture_output=True)
        assert result.returncode == 0, result.stderr
    for p in (path / 'export').rglob('*'):
        if p.is_file():
            assert (checkout / 'export' / p.relative_to(path / 'export')).read_bytes() == p.read_bytes()


def test_invalid_build_leaves_outputs_untouched(release, tmp_path):
    _, entries, _ = release
    invalid = copy.deepcopy(entries[:1])
    invalid[0]['members'][0]['ranges'] = [[999, 999]]
    for version, data in [(8, invalid), (None, entries), (True, entries)]:
        with pytest.raises(ValueError):
            dataset.build(data, None, version, tmp_path / 'dist', tmp_path / 'export')
        assert not (tmp_path / 'dist').exists() and not (tmp_path / 'export').exists()


def test_app_and_portable_outputs_cannot_overwrite_each_other(release, tmp_path):
    _, entries, _ = release
    output = tmp_path / 'same'
    with pytest.raises(ValueError, match='distinct'):
        dataset.build(entries, None, 8, output, output)
    assert not output.exists()


def test_oversized_table_reports_without_truncating_or_writing(release, tmp_path):
    _, entries, _ = release
    entry = copy.deepcopy(entries[0])
    entry['note'] = 'x' * 512_000
    with pytest.raises(ValueError, match='no rows truncated'):
        dataset.build([entry], None, 8, tmp_path / 'dist', tmp_path / 'export')
    assert not (tmp_path / 'dist').exists() and not (tmp_path / 'export').exists()


def test_rebuild_removes_obsolete_generated_tables(release, tmp_path):
    _, entries, _ = release
    output = tmp_path / 'export'
    (output / 'csv').mkdir(parents=True)
    (output / 'csv/999.csv').write_text('obsolete')
    (output / 'csv/999-02.csv').write_text('obsolete numbered part')
    (output / 'csv/README.md').write_text('keep')
    dataset.build(entries, None, 8, tmp_path / 'dist', output)
    assert not (output / 'csv/999.csv').exists()
    assert not (output / 'csv/999-02.csv').exists()
    assert (output / 'csv/README.md').read_text() == 'keep'


def test_future_imports_keep_current_export_coverage(tmp_path):
    future = tmp_path / 'future'
    shutil.copytree(ROOT / 'data', future / 'data')
    added = {'id': 'future-import-example', 'kind': 'pair', 'status': 'verified',
             'sources': [{'id': 'future', 'type': 'book', 'ref': 'Future book', 'locator': 'p. 1'}],
             'members': [{'ayah': ayah, 'ranges': [[1, 1]], 'source_ids': ['future']}
                         for ayah in ('46:1', '114:6')]}
    target = future / 'data/046.json'
    target.write_text(json.dumps([*(json.loads(target.read_text()) if target.exists() else []), added]))
    current = dataset.load_entries(future / 'data')
    assert len(current) == len(dataset.load_entries(ROOT / 'data')) + 1
    path = tmp_path / 'current'
    dataset.build(current, None, 8, path / 'dist', path / 'export')
    release = (path, [e for e in current if e['status'] == 'verified'], tanzil.load())
    test_every_entry_and_member_in_both_outputs(release)
    test_per_surah_tables_cover_combined_exactly(release)
    test_every_csv_embeds_both_unchanged_notices_in_first_data_row(release)


def test_explanations_export_only_on_covered_rows(slaughter_comparison, tmp_path):
    entry = slaughter_comparison
    entry['explanations'] = [{'source_id': 'milak-2a6656a64a0c', 'ayahs': ['2:49', '7:141'],
                              'quote': 'نص، "مقتبس"\nثانٍ', 'summary': 'يحتمل هذا الوجه.'}]
    dataset.build([entry], None, 10, tmp_path / 'dist', tmp_path / 'export')
    for folder in ('dist', 'export'):
        payload = json.loads((tmp_path / folder / 'mutashabihat.json').read_text())
        assert payload['entries'][0]['explanations'] == entry['explanations']
    covered = {f"{r['surah']}:{r['ayah']}": r['explanations']
               for r in rows(tmp_path / 'export/mutashabihat.csv')}
    assert covered['14:6'] == ''
    for key in ('2:49', '7:141'):
        assert 'ملخص بالذكاء الاصطناعي' in covered[key]
        assert '2:49، 7:141' in covered[key]
        assert entry['explanations'][0]['quote'] in covered[key]


def test_numbered_parts_reconstruct_combined_losslessly(release, tmp_path):
    _, entries, _ = release
    entry = copy.deepcopy(entries[0])
    entry['note'] = 'ع' * 130_000
    dataset.build([entry], None, 10, tmp_path / 'dist', tmp_path / 'export')
    output = tmp_path / 'export'
    parts = sorted((output / 'csv').glob('*.csv'))
    assert len(parts) == len(entry['members'])
    assert parts[0].stem.endswith('-01')
    assert parts[1].stem == parts[0].stem[:-2] + '02'
    assert all(p.stat().st_size < 512_000 for p in parts)
    combined = rows(output / 'mutashabihat.csv')
    stitched = [r for p in parts for r in rows(p)]
    for row in stitched[1:]:
        assert 'See LICENSE-TANZIL.txt.' in row['text_source']
        row['text_source'] = ATTRIBUTION
    assert stitched == combined


def test_single_row_at_exact_byte_limit_is_refused(release, tmp_path):
    _, entries, _ = release
    entry = copy.deepcopy(entries[0])
    entry['note'] = 'x' * 260_000
    output = tmp_path / 'export'
    dataset.build([entry], None, 10, tmp_path / 'dist', output)
    largest = max(p.stat().st_size for p in (output / 'csv').glob('*.csv'))
    entry['note'] += 'x' * (512_000 - largest)
    with pytest.raises(ValueError, match='no rows truncated'):
        dataset.build([entry], None, 10, tmp_path / 'dist2', tmp_path / 'export2')
    assert not (tmp_path / 'export2').exists()
