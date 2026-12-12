import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import zipfile

import pytest
from tools import dataset, tanzil

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def db(tmp_path):
    path = tmp_path / 'words.db'
    with sqlite3.connect(path) as db:
        db.execute('create table words(id integer,location text,surah integer,ayah integer,word integer,text text)')
        db.executemany('insert into words values(?,?,?,?,?,?)', [
            (1, '8:15:1', 8, 15, 1, 'يا ايها'), (2, '8:15:2', 8, 15, 2, 'الذين'),
            (3, '8:15:3', 8, 15, 3, 'امنوا'), (4, '8:15:4', 8, 15, 4, '١٥'),
            (5, '8:20:1', 8, 20, 1, 'يا ايها'), (6, '8:20:2', 8, 20, 2, '٢٠'),
            (7, '9:1:1', 9, 1, 1, 'اول'), (8, '9:1:2', 9, 1, 2, '١'),
            (9, '9:1:3', 9, 1, 3, 'اخر'), (10, '9:2:1', 9, 2, 1, 'ثان')])
    return path


@pytest.fixture
def entry():
    return {'id': 'example', 'kind': 'pair', 'status': 'verified',
            'sources': [{'id': 'owner', 'type': 'memorizer', 'ref': 'Owner', 'locator': 'R181'}],
            'members': [{'ayah': '8:15', 'ranges': [[1, 3]], 'source_ids': ['owner']},
                        {'ayah': '8:20', 'ranges': [[1, 1]], 'source_ids': ['owner']}]}


def test_cells_and_archive(db, entry, tmp_path):
    dataset._validate_entries([entry], dataset.read_words(db))
    cells = dataset.read_words(db)
    assert cells['8:15'][1] == 'يا ايها' and 4 not in cells['8:15']
    assert cells['9:1'] == {1: 'اول', 3: 'اخر'}
    archive = tmp_path / 'words.zip'
    with zipfile.ZipFile(archive, 'w') as z:
        z.write(db, 'imlaei-simple.db')
    assert dataset.read_words(archive) == cells


@pytest.mark.parametrize('change', [
    lambda e: e.update(status='unchecked'), lambda e: e.update(kind='guess'),
    lambda e: e.update(sources=[]), lambda e: e['members'][0].update(ranges=[]),
    lambda e: e['members'][0].update(ranges=[[0, 1]]),
    lambda e: e['members'][0].update(ranges=[[3, 1]]),
    lambda e: e['members'][0].update(ranges=[[1, True]]),
    lambda e: e['members'][0].update(ranges=[[1, '3']]),
    lambda e: e['members'][0].update(ranges=[[1, 3.0]]),
    lambda e: e['members'][0].update(ranges=[[1, 4]]),
    lambda e: e['members'][0].update(ranges=[[1, 1], [1, 2]]),
    lambda e: e['members'][0].update(ayah='08:15'),
    lambda e: e['members'][0].update(source_ids=[]),
    lambda e: e['members'][0].update(source_ids=['absent']),
    lambda e: e['members'][0].update(diff=[[1, 1]]),
    lambda e: e['members'].append(copy.deepcopy(e['members'][0])),
])
def test_invalid_contract(db, entry, change):
    change(entry)
    with pytest.raises(ValueError):
        dataset._validate_entries([entry], dataset.read_words(db))


def test_missing_db_and_cross_file_ids(db, entry, tmp_path):
    with pytest.raises(ValueError, match='word'):
        dataset.validate_entries([entry], tmp_path / 'absent.db')
    data = tmp_path / 'data'; data.mkdir()
    (data / '008.json').write_text(json.dumps([entry]))
    other = copy.deepcopy(entry)
    other['members'] = [{'ayah': ayah, 'ranges': [[1, 1]], 'source_ids': ['owner']}
                        for ayah in ['9:1', '9:2']]
    (data / '009.json').write_text(json.dumps([other]))
    with pytest.raises(ValueError, match='Duplicate entry id'):
        dataset._load_entries(data, dataset.read_words(db))
    result = subprocess.run([sys.executable, str(ROOT / 'tools/dataset.py'), 'validate',
                             '--words', str(tmp_path / 'absent.db')], capture_output=True)
    assert result.returncode != 0 and b'Missing word table' in result.stderr
    with pytest.raises(ValueError, match='QUL/Tanzil ayah coverage mismatch'):
        dataset.validate_entries([entry], db)


def test_optional_crosscheck_rejects_changed_cell_ids(db):
    corpus = tanzil.Corpus({}, {}, dataset.read_words(db), {})
    assert dataset.validation_cells(corpus, db) == corpus.cells
    del corpus.cells['9:1'][3]
    with pytest.raises(ValueError, match='word-cell mismatch: 9:1'):
        dataset.validation_cells(corpus, db)


def test_build_indexes_verified_only_deterministic(db, entry, tmp_path):
    candidate = copy.deepcopy(entry); candidate.update(id='candidate', status='candidate')
    first = dataset.build([entry, candidate], None, 1, tmp_path / 'a', tmp_path / 'export-a')
    second = dataset.build([candidate, entry], None, 1, tmp_path / 'b', tmp_path / 'export-b')
    assert first == second
    payload = json.loads((tmp_path / 'a/mutashabihat.json').read_text())
    assert [e['id'] for e in payload['entries']] == ['example']
    assert payload['by_surah'] == {'8': ['example']}
    assert payload['by_word']['8:15:1'] == ['example']
    assert '8:15:4' not in payload['by_word']
    raw = (tmp_path / 'a/mutashabihat.json').read_bytes()
    assert first['sha256'] == hashlib.sha256(raw).hexdigest() and first['bytes'] == len(raw)
    assert first['url'] == 'releases/1/mutashabihat.json'


def test_seed_semantics_survive_a_future_containing_import(tmp_path, monkeypatch, release8_snapshot):
    cells = tanzil.load().cells
    ayahs = {m['ayah'] for e in release8_snapshot['after']
             if any(s['id'] == 'owner' for s in e['sources']) for m in e['members']}
    imported = {'id': 'future-owner-superset', 'kind': 'family', 'status': 'verified',
                'sources': [{'id': 'future', 'type': 'book', 'ref': 'Future book', 'locator': 'p. 1'}],
                'members': [{'ayah': ayah, 'ranges': [[1, max(cells[ayah])]],
                             'source_ids': ['future'], 'diff': [[1, 1]],
                             'diff_source_ids': ['future'], 'diff_evidence': 'Future book, p. 1 names word one.'}
                            for ayah in sorted(ayahs | {'114:6'})]}
    merged, _ = dataset.merge_entries([*release8_snapshot['after'], imported])
    directory = tmp_path / 'data'
    directory.mkdir()
    by_surah = {}
    for entry in merged:
        owner = min(int(m['ayah'].split(':')[0]) for m in entry['members'])
        by_surah.setdefault(owner, []).append(entry)
    for surah, entries in by_surah.items():
        (directory / f'{surah:03}.json').write_text(json.dumps(entries, ensure_ascii=False, indent=2) + '\n')
    monkeypatch.setattr(sys.modules[__name__], 'ROOT', tmp_path)
    test_seed_semantics_and_highlight_evidence()


def test_seed_semantics_and_highlight_evidence():
    entries = [e for e in dataset.load_entries(ROOT / 'data')
               if any(s['id'] == 'owner' for s in e['sources'])]
    assert entries and all(e['status'] == 'verified' for e in entries)
    cells = tanzil.load().cells
    expected = {
        'yusuf-guardians': {'12:11': 'وَإِنَّا لَهُۥ لَنَـٰصِحُونَ', '12:12': 'وَإِنَّا لَهُۥ لَحَـٰفِظُونَ'},
        'nahl-witness': {'16:84': 'وَيَوْمَ نَبْعَثُ مِن كُلِّ أُمَّةٍ شَهِيدًا',
                         '16:89': 'وَيَوْمَ نَبْعَثُ فِى كُلِّ أُمَّةٍ شَهِيدًا'},
        'nahl-guidance': {'16:89': 'وَهُدًى وَرَحْمَةً وَبُشْرَىٰ لِلْمُسْلِمِينَ',
                          '16:102': 'وَهُدًى وَبُشْرَىٰ لِلْمُسْلِمِينَ'},
        'nahl-naml-grief': {'16:127': 'وَلَا تَحْزَنْ عَلَيْهِمْ وَلَا تَكُ فِى ضَيْقٍ مِّمَّا يَمْكُرُونَ',
                            '27:70': 'وَلَا تَحْزَنْ عَلَيْهِمْ وَلَا تَكُن فِى ضَيْقٍ مِّمَّا يَمْكُرُونَ'},
        'anfal-believers': {f'8:{a}': 'يَـٰٓأَيُّهَا ٱلَّذِينَ ' +
                           ('ءَامَنُوا۟' if a in (24, 27) else 'ءَامَنُوٓا۟')
                           for a in [15, 20, 24, 27, 29, 45]},
        'anfal-prophet': {f'8:{a}': 'يَـٰٓأَيُّهَا ٱلنَّبِىُّ' for a in [64, 65, 70]},
        'ma-kasabat-amilat': {**{a: 'مَا كَسَبَتْ' for a in ['2:134','2:141','2:286']},
                              **{a: 'مَّا كَسَبَتْ' for a in ['2:281','3:25','3:161','14:51']},
                              **{a: 'مَّا عَمِلَتْ' for a in ['3:30','16:111','39:70']}},
    }
    for ident, phrases in expected.items():
        matches = [e for e in entries if phrases.keys() <= {
            m['ayah'] for m in e['members'] if 'owner' in m['source_ids']}]
        assert matches, ident
        for entry in matches:
            for member in entry['members']:
                if member['ayah'] not in phrases:
                    continue
                passages = [' '.join(t for w in range(lo, hi + 1) for t in cells[member['ayah']][w])
                            for lo, hi in member['ranges']]
                assert any(phrases[member['ayah']] in passage for passage in passages), (ident, member['ayah'])
    for entry in entries:
        sources = {s['id'] for s in entry['sources']}
        for member in entry['members']:
            if 'diff' in member:
                assert member['diff_source_ids'] and set(member['diff_source_ids']) <= sources
                assert member['diff_evidence'].strip()
