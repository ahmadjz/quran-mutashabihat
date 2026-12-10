import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import zipfile

import pytest
from tools import dataset

ROOT = Path(__file__).resolve().parents[1]
WORDS = ROOT.parent / 'Quran/assets-src/qul-v4/words/imlaei-simple.db'


@pytest.fixture
def db(tmp_path):
    path = tmp_path / 'words.db'
    with sqlite3.connect(path) as db:
        db.execute('create table words(id integer,location text,surah integer,ayah integer,word integer,text text)')
        db.executemany('insert into words values(?,?,?,?,?,?)', [
            (1, '8:15:1', 8, 15, 1, 'يا ايها'), (2, '8:15:2', 8, 15, 2, 'الذين'),
            (3, '8:15:3', 8, 15, 3, 'امنوا'), (4, '8:15:4', 8, 15, 4, '١٥'),
            (5, '8:20:1', 8, 20, 1, 'يا ايها'), (6, '8:20:2', 8, 20, 2, '٢٠'),
            # A number row before the final lexical cell must not renumber it.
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
    dataset.validate_entries([entry], db)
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
        dataset.validate_entries([entry], db)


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
        dataset.load_entries(data, db)
    result = subprocess.run([sys.executable, str(ROOT / 'tools/dataset.py'), 'validate'], capture_output=True)
    assert result.returncode != 0 and b'--words' in result.stderr


def test_build_indexes_verified_only_deterministic(db, entry, tmp_path):
    candidate = copy.deepcopy(entry); candidate.update(id='candidate', status='candidate')
    first = dataset.build([entry, candidate], db, 1, tmp_path / 'a')
    second = dataset.build([candidate, entry], db, 1, tmp_path / 'b')
    assert first == second
    payload = json.loads((tmp_path / 'a/mutashabihat.json').read_text())
    assert [e['id'] for e in payload['entries']] == ['example']
    assert payload['by_surah'] == {'8': ['example']}
    assert payload['by_word']['8:15:1'] == ['example']
    assert '8:15:4' not in payload['by_word']
    raw = (tmp_path / 'a/mutashabihat.json').read_bytes()
    assert first['sha256'] == hashlib.sha256(raw).hexdigest() and first['bytes'] == len(raw)
    assert first['url'] == 'releases/1/mutashabihat.json'


# Hand-reviewed short phrase fixtures, not a copied QUL table or full-ayah text.
def test_seed_semantics_and_highlight_evidence():
    entries = dataset.load_entries(ROOT / 'data', WORDS)
    assert len(entries) == 7 and all(e['status'] == 'verified' for e in entries)
    cells = dataset.read_words(WORDS)
    by_id = {e['id']: e for e in entries}
    expected = {
        'yusuf-guardians': {'12:11': 'وانا له لناصحون', '12:12': 'وانا له لحافظون'},
        'nahl-witness': {'16:84': 'ويوم نبعث من كل امة شهيدا', '16:89': 'ويوم نبعث في كل امة شهيدا'},
        'nahl-guidance': {'16:89': 'وهدى ورحمة وبشرى للمسلمين', '16:102': 'وهدى وبشرى للمسلمين'},
        'nahl-naml-grief': {'16:127': 'ولا تحزن عليهم ولا تك في ضيق مما يمكرون', '27:70': 'ولا تحزن عليهم ولا تكن في ضيق مما يمكرون'},
        'anfal-believers': {f'8:{a}': 'يا ايها الذين امنوا' for a in [15, 20, 24, 27, 29, 45]},
        'anfal-prophet': {f'8:{a}': 'يا ايها النبي' for a in [64, 65, 70]},
        'ma-kasabat-amilat': {**{a: 'ما كسبت' for a in ['2:134','2:141','2:281','2:286','3:25','3:161','14:51']},
                              **{a: 'ما عملت' for a in ['3:30','16:111','39:70']}},
    }
    assert by_id.keys() == expected.keys()
    for ident, phrases in expected.items():
        members = by_id[ident]['members']
        assert {m['ayah'] for m in members} == phrases.keys()
        for member in members:
            actual = ' '.join(cells[member['ayah']][w] for lo, hi in member['ranges'] for w in range(lo, hi + 1))
            assert actual == phrases[member['ayah']]
            if ident == 'ma-kasabat-amilat':
                assert member['diff'] == [[member['ranges'][0][1]] * 2]
                assert member['diff_source_ids'] == ['owner'] and 'R183' in member['diff_evidence']
            else:
                assert 'diff' not in member  # Inclusion alone does not substantiate highlights.
