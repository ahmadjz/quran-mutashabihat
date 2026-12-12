"""Pinned, verbatim Tanzil text and its documented word-cell mapping."""

from dataclasses import dataclass
import hashlib
from pathlib import Path


DIRECTORY = Path(__file__).resolve().parents[1] / 'third_party/tanzil'
SOURCES = {
    'uthmani': ('quran-uthmani.txt', 'uthmani',
                '7f30c647331a61100ebf24a80507dc0fcdd9f2df97f1312b5b2dfcb982a7f326'),
    'plain': ('quran-simple-clean.txt', 'simple-clean',
              '1862ee63c70fbfc6285e0bb0b9587b89beb5b7891109a4d543d9d2cf8283e8c8'),
}
SIGNS = frozenset('ۖۗۘۙۚۛۜ۞۩')
DOWNLOAD = ('https://tanzil.net/pub/download/index.php?marks=true&sajdah=true&rub=true&'
            'tatweel=true&quranType={variant}&outType=txt-2&agree=true')
AYAH_COUNTS = (
    7,286,200,176,120,165,206,75,129,109,123,111,43,52,99,128,111,110,98,
    135,112,78,118,64,77,227,93,88,69,60,34,30,73,54,45,83,182,88,75,85,
    54,53,89,59,37,35,38,29,18,45,60,49,62,55,78,96,29,22,24,13,14,11,
    11,18,12,12,30,52,52,44,28,28,20,56,40,31,50,40,46,42,29,19,36,25,
    22,17,19,26,30,20,15,21,11,8,8,19,5,8,8,11,11,8,3,9,5,4,7,3,6,3,5,4,5,6,
)


@dataclass
class Corpus:
    uthmani: dict
    plain: dict
    cells: dict
    provenance: dict


def word_tokens(ayah, text):
    """Return exact tokens grouped into cells, without modifying source text."""
    tokens = [t for t in text.split() if not set(t) <= SIGNS]
    surah, number = map(int, ayah.split(':'))
    if number == 1 and surah not in (1, 9):
        tokens = tokens[4:]
    groups = [(token,) for token in tokens]
    if ayah == '37:130':
        if tokens != ['سَلَـٰمٌ', 'عَلَىٰٓ', 'إِلْ', 'يَاسِينَ']:
            raise ValueError('Unexpected Tanzil text at 37:130')
        groups = [groups[0], groups[1], tuple(tokens[2:])]
    return groups


def load(directory=DIRECTORY):
    texts, provenance = {}, {}
    expected = {f'{s}:{a}' for s, count in enumerate(AYAH_COUNTS, 1)
                for a in range(1, count + 1)}
    for key, (name, variant, digest) in SOURCES.items():
        raw = (Path(directory) / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f'Tanzil SHA-256 mismatch: {name}')
        decoded = raw.decode('utf-8')
        rows = {}
        for line in decoded.splitlines():
            if not line or line.startswith('#'):
                continue
            surah, ayah, text = line.split('|', 2)
            coordinate = f'{surah}:{ayah}'
            if coordinate in rows:
                raise ValueError(f'Duplicate Tanzil ayah: {coordinate}')
            rows[coordinate] = text
        if rows.keys() != expected:
            raise ValueError(f'Unexpected Tanzil ayah coverage: {name}')
        texts[key] = rows
        provenance[key] = {
            'name': f'Tanzil {"Uthmani" if key == "uthmani" else "Simple Clean"}',
            'version': '1.1', 'url': 'https://tanzil.net',
            'download_url': DOWNLOAD.format(variant=variant),
            'sha256': digest, 'license': 'CC-BY-3.0',
            'license_url': 'https://creativecommons.org/licenses/by/3.0/',
            'notice': decoded[decoded.index('# PLEASE DO NOT REMOVE'):],
        }
    cells = {ayah: dict(enumerate(word_tokens(ayah, text), 1))
             for ayah, text in texts['uthmani'].items()}
    return Corpus(texts['uthmani'], texts['plain'], cells, provenance)
