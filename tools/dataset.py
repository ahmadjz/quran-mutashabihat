"""Validate independently curated coordinates against a private QUL Imlaei table."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import zipfile

from jsonschema import Draft202012Validator, ValidationError

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / 'schema.json').read_text())
VALIDATOR = Draft202012Validator(SCHEMA)
MAX_VERSION = 2147483647


def read_words(path):
    path = Path(path)
    if not path.is_file():
        raise ValueError(f'Missing word table: {path}')
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            candidates = [i for i in archive.infolist()
                          if Path(i.filename).name in ('imlaei.db', 'imlaei-simple.db')]
            if len(candidates) != 1 or candidates[0].file_size > 100_000_000:
                raise ValueError('word archive must contain exactly one bounded Imlaei database; qul.zip is matching data')
            with tempfile.TemporaryDirectory() as temp:
                db = Path(temp) / 'words.db'
                db.write_bytes(archive.read(candidates[0]))
                return read_words(db)
    result = {}
    try:
        with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
            for location, surah, ayah, word, text in db.execute(
                    'SELECT location,surah,ayah,word,text FROM words ORDER BY id'):
                if (type(surah) is not int or type(ayah) is not int or type(word) is not int
                        or not 1 <= surah <= 114 or ayah < 1 or word < 1
                        or location != f'{surah}:{ayah}:{word}' or not isinstance(text, str)):
                    raise ValueError('Invalid word table location')
                # Preserve the original index. A two-token cell still occupies one slot.
                clean = text.translate(str.maketrans('', '', '\u200f۞۩')).strip()
                if not clean or clean.isdigit():
                    continue
                cells = result.setdefault(f'{surah}:{ayah}', {})
                if word in cells:
                    raise ValueError('Duplicate word table cell')
                cells[word] = clean
    except sqlite3.Error as error:
        raise ValueError(f'Cannot read word table: {error}') from error
    if not result:
        raise ValueError('Empty word table')
    return result


def positions(ranges):
    result = set()
    previous = 0
    for lo, hi in ranges:
        if type(lo) is not int or type(hi) is not int or lo > hi or lo <= previous or hi > 1000:
            raise ValueError('Ranges must be sorted, disjoint, bounded and increasing')
        result.update(range(lo, hi + 1)); previous = hi
    return result


def validate_entries(entries, words):
    cells = read_words(words)
    if not isinstance(entries, list):
        raise ValueError('Dataset must be a list')
    seen = set()
    for entry in entries:
        try:
            VALIDATOR.validate(entry)
        except ValidationError as error:
            raise ValueError(f'Invalid entry: {error.message}') from error
        if entry['id'] in seen:
            raise ValueError(f'Duplicate entry id: {entry["id"]}')
        seen.add(entry['id'])
        if entry['kind'] == 'pair' and len(entry['members']) != 2:
            raise ValueError('A pair must have exactly two members')
        source_ids = [s['id'] for s in entry['sources']]
        if len(set(source_ids)) != len(source_ids):
            raise ValueError('Duplicate source id')
        for source in entry['sources']:
            if any(not source[k].strip() for k in ('ref', 'locator')):
                raise ValueError('Empty source citation')
        ayahs = set()
        for member in entry['members']:
            ayah = member['ayah']
            if ayah in ayahs:
                raise ValueError('Duplicate member; combine ranges in one member')
            ayahs.add(ayah)
            span = positions(member['ranges'])
            if ayah not in cells or not span <= cells[ayah].keys():
                raise ValueError(f'Unknown or non-lexical word cell: {ayah}')
            for key in ('source_ids', 'diff_source_ids'):
                if key in member and not set(member[key]) <= set(source_ids):
                    raise ValueError('Unknown source reference')
            if 'diff' in member:
                if not positions(member['diff']) <= span or not member['diff_evidence'].strip():
                    raise ValueError('Diff requires contained cells and explicit source evidence')
    return entries


def load_entries(directory, words):
    entries = []
    files = sorted(Path(directory).glob('*.json'))
    if not files:
        raise ValueError('No entry files')
    for path in files:
        if not re.fullmatch(r'[0-9]{3}\.json', path.name) or path.is_symlink():
            raise ValueError('Entry files must be regular NNN.json files')
        rows = json.loads(path.read_text())
        if not isinstance(rows, list):
            raise ValueError('Each entry file must contain an array')
        validate_entries(rows, words)
        for entry in rows:
            owner_surah = min(int(m['ayah'].split(':')[0]) for m in entry['members'])
            if path.stem != f'{owner_surah:03}':
                raise ValueError('Store a cross-surah entry once under its lowest surah')
        entries.extend(rows)
    return validate_entries(entries, words)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode()


def build(entries, words, version, output):
    validate_entries(entries, words)
    if type(version) is not int or not 1 <= version <= MAX_VERSION:
        raise ValueError('Invalid release version')
    shipped = sorted((e for e in entries if e['status'] == 'verified'), key=lambda e: e['id'])
    by_word, by_surah = {}, {}
    for entry in shipped:
        for member in entry['members']:
            surah = member['ayah'].split(':')[0]
            ids = by_surah.setdefault(surah, [])
            if entry['id'] not in ids: ids.append(entry['id'])
            for word in sorted(positions(member['ranges'])):
                by_word.setdefault(f'{member["ayah"]}:{word}', []).append(entry['id'])
    payload = {'schema': 1, 'version': version, 'word_system': 'qul-v4-hafs',
               'entries': shipped, 'by_surah': by_surah, 'by_word': by_word}
    raw = encode(payload)
    manifest = {'schema': 1, 'version': version, 'url': f'releases/{version}/mutashabihat.json',
                'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
    output = Path(output); output.mkdir(parents=True, exist_ok=True)
    (output / 'mutashabihat.json').write_bytes(raw)
    (output / 'version.json').write_bytes(encode(manifest))
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['validate', 'build'])
    parser.add_argument('--words', required=True, type=Path, help='Private imlaei[-simple].db or its ZIP (not qul.zip)')
    parser.add_argument('--data', type=Path, default=ROOT / 'data')
    parser.add_argument('--version', type=int)
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    args = parser.parse_args()
    try:
        entries = load_entries(args.data, args.words)
        if args.action == 'build':
            print(json.dumps(build(entries, args.words, args.version, args.output), sort_keys=True))
        else: print(f'Validated {len(entries)} entries against private word table')
    except (ValueError, OSError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__': main()
