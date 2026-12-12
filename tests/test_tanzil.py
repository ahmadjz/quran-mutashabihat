import hashlib
from pathlib import Path
import re

import pytest
from tools import tanzil


ROOT = Path(__file__).resolve().parents[1]
EXPECTED_HASHES = {
    'quran-uthmani.txt': '7f30c647331a61100ebf24a80507dc0fcdd9f2df97f1312b5b2dfcb982a7f326',
    'quran-simple-clean.txt': '1862ee63c70fbfc6285e0bb0b9587b89beb5b7891109a4d543d9d2cf8283e8c8',
}


def test_pinned_sources_and_notices(tmp_path):
    corpus = tanzil.load()
    for name, digest in EXPECTED_HASHES.items():
        raw = (ROOT / 'third_party/tanzil' / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest
        notice = raw.decode().split('# PLEASE DO NOT REMOVE', 1)[1]
        variant = 'uthmani' if name == 'quran-uthmani.txt' else 'plain'
        assert corpus.provenance[variant]['notice'] == '# PLEASE DO NOT REMOVE' + notice
        assert corpus.provenance[variant]['sha256'] == digest
        (tmp_path / name).write_bytes(raw)
    altered = tmp_path / 'quran-uthmani.txt'
    altered.write_bytes(altered.read_bytes().replace(b'1|1|', b'1|2|', 1))
    with pytest.raises(ValueError, match='SHA-256'):
        tanzil.load(tmp_path)
    altered.unlink()
    with pytest.raises((OSError, ValueError)):
        tanzil.load(tmp_path)


def test_exhaustive_6236_ayah_alignment():
    corpus = tanzil.load()
    assert len(corpus.uthmani) == len(corpus.plain) == len(corpus.cells) == 6236
    assert corpus.uthmani.keys() == corpus.plain.keys() == corpus.cells.keys()
    assert {int(k.split(':')[0]) for k in corpus.cells} == set(range(1, 115))
    for ayah, text in corpus.uthmani.items():
        # Independent reference enumeration over the untouched pinned source.
        expected = [m.group() for m in re.finditer(r'\S+', text)
                    if not re.fullmatch('[ۖۗۘۙۚۛۜ۞۩]+', m.group())]
        surah, number = map(int, ayah.split(':'))
        if number == 1 and surah not in (1, 9):
            expected = expected[4:]
        groups = [(token,) for token in expected]
        if ayah == '37:130':
            assert expected == ['سَلَـٰمٌ', 'عَلَىٰٓ', 'إِلْ', 'يَاسِينَ']
            groups = [(expected[0],), (expected[1],), tuple(expected[2:])]
        assert corpus.cells[ayah] == dict(enumerate(groups, 1)), ayah
        assert [t for group in corpus.cells[ayah].values() for t in group] == expected
    assert sum(1 for k in corpus.cells if k.endswith(':1') and k not in ('1:1', '9:1')) == 112


def test_basmala_signs_and_exception():
    corpus = tanzil.load()
    assert len(corpus.cells['1:1']) == 4
    assert corpus.cells['2:1'] == {1: ('الٓمٓ',)}
    assert corpus.cells['9:1'][1] == ('بَرَآءَةٌ',)
    assert 'بِسْمِ' in corpus.cells['27:30'][5]
    assert corpus.cells['37:130'][3] == ('إِلْ', 'يَاسِينَ')
    assert len(corpus.cells['37:130']) == 3
    assert tanzil.word_tokens('9:2', 'أ ۖ ۞۩ بۖ') == [('أ',), ('بۖ',)]
    assert corpus.cells['8:15'][1] == ('يَـٰٓأَيُّهَا',)
    assert corpus.cells['12:11'][2] == ('يَـٰٓأَبَانَا',)
    assert corpus.uthmani['112:1'].startswith('بِسْمِ ٱللَّهِ')
    assert corpus.plain['112:1'] == 'بسم الله الرحمن الرحيم قل هو الله أحد'
