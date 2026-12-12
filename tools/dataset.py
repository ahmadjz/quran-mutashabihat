import argparse
import copy
import hashlib
import itertools
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import zipfile

from jsonschema import Draft202012Validator, ValidationError

if __package__:
    from . import tanzil
    from . import export as portable
else:
    import tanzil
    import export as portable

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


def validation_cells(corpus, words=None):
    if words is not None:
        private = read_words(words)
        if private.keys() != corpus.cells.keys():
            raise ValueError('QUL/Tanzil ayah coverage mismatch')
        for ayah, cells in corpus.cells.items():
            if private[ayah].keys() != cells.keys():
                raise ValueError(f'QUL/Tanzil word-cell mismatch: {ayah}')
    return corpus.cells


def validate_entries(entries, words=None, *, corpus=None):
    corpus = tanzil.load() if corpus is None else corpus
    return _validate_entries(entries, validation_cells(corpus, words))


def _validate_entries(entries, cells, *, relationships=True):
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
        books = {s['id'] for s in entry['sources'] if s['type'] == 'book'}
        for explanation in entry.get('explanations', []):
            source_id = explanation['source_id']
            supported = {m['ayah'] for m in entry['members'] if source_id in m['source_ids']}
            if source_id not in books or not set(explanation['ayahs']) <= supported:
                raise ValueError(f'Explanation requires a book citation supporting every covered ayah: {source_id}')
    if relationships:
        for a, b, relation in related_entries(entries):
            if not merge_skips(a, b):
                raise ValueError(f'Unmerged {relation}: {a["id"]} -> {b["id"]}')
    return entries


def ayah_set(entry):
    return frozenset(m['ayah'] for m in entry['members'])


def related_entries(entries):
    for a, b in itertools.combinations(sorted(entries, key=lambda e: e['id']), 2):
        left, right = ayah_set(a), ayah_set(b)
        if left == right:
            yield b, a, 'equal'
        elif left < right:
            yield a, b, 'contained'
        elif right < left:
            yield b, a, 'contained'


def merge_skips(a, b):
    reasons = []
    if (a['kind'] == 'continuation') != (b['kind'] == 'continuation'):
        reasons.append('kind_mismatch')
    if a['status'] != b['status']:
        reasons.append('mixed_status')
    return reasons


def overlap_summary(entries):
    relations = list(related_entries(entries))
    return {'entries': len(entries), 'members': sum(len(e['members']) for e in entries),
            'identical_sets': sum(r == 'equal' for _, _, r in relations),
            'strict_subsets': sum(r == 'contained' for _, _, r in relations),
            'mergeable_pairs': sum(not merge_skips(a, b) for a, b, _ in relations)}


def partial_overlaps(entries):
    result = []
    for a, b in itertools.combinations(sorted(entries, key=lambda e: e['id']), 2):
        left, right = ayah_set(a), ayah_set(b)
        shared = left & right
        if len(shared) >= 2 and not (left <= right or right <= left):
            result.append({'left': a['id'], 'right': b['id'],
                           'shared_ayahs': sorted(shared, key=lambda x: tuple(map(int, x.split(':'))))})
    return result


def cell_ranges(cells):
    result = []
    for cell in sorted(cells):
        if result and result[-1][1] + 1 == cell:
            result[-1][1] = cell
        else:
            result.append([cell, cell])
    return result


def citation(source):
    return tuple(source[k] for k in ('type', 'ref', 'locator'))


def evidence_blocks(member, mapping):
    def replace(match):
        labels = match[1].split(',')
        return ('[' + ','.join(sorted({mapping[s] for s in labels})) + ']'
                if all(s in mapping for s in labels) else match[0])

    labels = ','.join(sorted({mapping[s] for s in member['diff_source_ids']}))
    blocks = []
    for block in member['diff_evidence'].split('\n\n'):
        tagged = re.match(r'^\[([a-z0-9,-]+)\] ', block)
        known = tagged and all(s in mapping for s in tagged[1].split(','))
        block = re.sub(r'\[([a-z0-9,-]+)\]', replace, block)
        blocks.append(block if known else f'[{labels}] {block}')
    return blocks


def combine_entries(target, contributors, aliases):
    if len(contributors) == 1:
        return copy.deepcopy(target)
    result = copy.deepcopy(target)
    reserved = {s['id'] for e in contributors for s in e['sources']}
    sources, identities, maps = {}, {}, {}
    ordered = [target] + sorted((e for e in contributors if e['id'] != target['id']),
                                key=lambda e: e['id'])
    for entry in ordered:
        mapping = maps[entry['id']] = {}
        for source in sorted(entry['sources'], key=lambda s: s['id']):
            identity, original = citation(source), source['id']
            chosen = identities.get(identity)
            if chosen is None:
                chosen = original
                if chosen in sources:
                    suffix = hashlib.sha256(encode(identity)).hexdigest()[:12]
                    chosen = f'{original}-{suffix}'
                    while chosen in reserved or chosen in sources:
                        chosen += '-x'
                sources[chosen] = dict(source, id=chosen)
                identities[identity] = chosen
            mapping[original] = chosen
            if original != chosen:
                aliases.append({'entry': entry['id'], 'source_id': original,
                                'target': target['id'], 'alias': chosen,
                                'citation': list(identity)})
    result['sources'] = [sources[k] for k in sorted(sources)]
    explanations = {}
    for entry in ordered:
        for explanation in entry.get('explanations', []):
            source = maps[entry['id']][explanation['source_id']]
            ayahs = sorted(explanation['ayahs'], key=lambda ayah: tuple(map(int, ayah.split(':'))))
            item = dict(explanation, source_id=source, ayahs=ayahs)
            key = (source, tuple(ayahs), item['quote'], item['summary'])
            explanations[key] = item
    if explanations:
        result['explanations'] = [explanations[key] for key in sorted(explanations)]
    for member in result['members']:
        support = [(e, m) for e in contributors for m in e['members'] if m['ayah'] == member['ayah']]
        if len(support) == 1 and all(k == v for k, v in maps[target['id']].items()):
            continue
        member['ranges'] = cell_ranges(set().union(*(positions(m['ranges']) for _, m in support)))
        member['source_ids'] = sorted({maps[e['id']][s] for e, m in support for s in m['source_ids']})
        differing = [(e, m) for e, m in support if 'diff' in m]
        if differing:
            member['diff'] = cell_ranges(set().union(*(positions(m['diff']) for _, m in differing)))
            member['diff_source_ids'] = sorted({maps[e['id']][s] for e, m in differing
                                                 for s in m['diff_source_ids']})
            member['diff_evidence'] = '\n\n'.join(sorted({block for e, m in differing
                                                        for block in evidence_blocks(m, maps[e['id']])}))
    notes = sorted({block for e in contributors if 'note' in e
                    for block in e['note'].split('\n\n') if block})
    if notes:
        result['note'] = '\n\n'.join(notes)
    return result


def merge_entries(entries, words=None, *, corpus=None):
    corpus = tanzil.load() if corpus is None else corpus
    cells = validation_cells(corpus, words)
    _validate_entries(entries, cells, relationships=False)
    relations = list(related_entries(entries))
    merges, skips = [], []
    for child, target, relation in relations:
        reasons = merge_skips(child, target)
        record = {'child': child['id'], 'target': target['id'], 'relation': relation}
        if reasons:
            skips.append(dict(record, reasons=reasons))
        else:
            merges.append(record)
    removed = {m['child'] for m in merges}
    survivors = sorted((e for e in entries if e['id'] not in removed), key=lambda e: e['id'])
    contributions = {e['id']: [e] for e in survivors}
    final = {}
    for child in sorted((e for e in entries if e['id'] in removed),
                        key=lambda e: (len(e['members']), e['id'])):
        targets = [e for e in survivors if ayah_set(child) <= ayah_set(e) and not merge_skips(child, e)]
        final[child['id']] = [e['id'] for e in targets]
        for target in targets:
            contributions[target['id']].append(child)
    aliases = []
    merged = [combine_entries(e, contributions[e['id']], aliases) for e in survivors]
    _validate_entries(merged, cells)
    report = {'schema': 1, 'input_sha256': hashlib.sha256(encode(sorted(entries, key=lambda e: e['id']))).hexdigest(),
              'policy': {'equal_sets': 'lexical-minimum-id', 'kinds': 'pair/family or continuation/continuation',
                         'status': 'same-status-only'},
              'before': overlap_summary(entries), 'after': overlap_summary(merged),
              'merges': merges, 'removed_to_final': final, 'source_aliases': aliases, 'skips': skips,
              'partial_overlaps_before': partial_overlaps(entries),
              'partial_overlaps_after': partial_overlaps(merged)}
    return merged, report


def load_entries(directory, words=None, *, corpus=None):
    corpus = tanzil.load() if corpus is None else corpus
    return _load_entries(directory, validation_cells(corpus, words))


def _load_entries(directory, cells, *, relationships=True):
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
        _validate_entries(rows, cells, relationships=False)
        for entry in rows:
            owner_surah = min(int(m['ayah'].split(':')[0]) for m in entry['members'])
            if path.stem != f'{owner_surah:03}':
                raise ValueError('Store a cross-surah entry once under its lowest surah')
        entries.extend(rows)
    return _validate_entries(entries, cells, relationships=relationships)


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode()


def build(entries, words, version, output, export_output=ROOT / 'export', *, corpus=None):
    corpus = tanzil.load() if corpus is None else corpus
    validate_entries(entries, words, corpus=corpus)
    if type(version) is not int or not 1 <= version <= MAX_VERSION:
        raise ValueError('Invalid release version')
    if Path(output).resolve() == Path(export_output).resolve():
        raise ValueError('App and portable output directories must be distinct')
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
    if len(raw) > 10_000_000:
        raise ValueError(f'App payload exceeds the schema-1 reader limit: {len(raw)} bytes')
    manifest = {'schema': 1, 'version': version, 'url': f'releases/{version}/mutashabihat.json',
                'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
    exports = portable.artifacts(shipped, corpus, version)
    output = Path(output); output.mkdir(parents=True, exist_ok=True)
    (output / 'mutashabihat.json').write_bytes(raw)
    (output / 'version.json').write_bytes(encode(manifest))
    portable.write(exports, export_output)
    return manifest


def main():
    parser = argparse.ArgumentParser(description='Validate coordinates against pinned Tanzil text and build app/portable datasets.')
    parser.add_argument('action', choices=['validate', 'build', 'merge'])
    parser.add_argument('--words', type=Path, help='Optional full QUL cross-check: private imlaei[-simple].db or its ZIP (not qul.zip)')
    parser.add_argument('--data', type=Path, default=ROOT / 'data')
    parser.add_argument('--version', type=int)
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    parser.add_argument('--export-output', type=Path, default=ROOT / 'export')
    parser.add_argument('--report', type=Path, help='Merge report; default reports/merge-<input-sha256>.json')
    args = parser.parse_args()
    try:
        corpus = tanzil.load()
        if args.action == 'merge':
            entries = _load_entries(args.data, validation_cells(corpus, args.words), relationships=False)
            merged, report = merge_entries(entries, corpus=corpus)
            report_path = args.report or ROOT / 'reports' / f'merge-{report["input_sha256"]}.json'
            if report_path.resolve().is_relative_to(args.data.resolve()) or report_path.is_symlink():
                raise ValueError('Merge report must be outside data and must not be a symlink')
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
            by_file = {path: [] for path in sorted(args.data.glob('*.json'))}
            by_id = {entry['id']: entry for entry in merged}
            for original in entries:
                if original['id'] not in by_id:
                    continue
                entry = by_id[original['id']]
                owner = min(int(m['ayah'].split(':')[0]) for m in entry['members'])
                by_file[args.data / f'{owner:03}.json'].append(entry)
            for path, rows in by_file.items():
                raw = json.dumps(rows, ensure_ascii=False, indent=2) + '\n'
                if path.read_text() != raw:
                    path.write_text(raw)
            print(json.dumps({'report': str(report_path), 'before': report['before'], 'after': report['after']}))
            return
        entries = load_entries(args.data, args.words, corpus=corpus)
        if args.action == 'build':
            print(json.dumps(build(entries, None, args.version, args.output,
                                   args.export_output, corpus=corpus), sort_keys=True))
        else:
            suffix = '; QUL cross-check: all 6,236 ayahs' if args.words else ''
            print(f'Validated {len(entries)} entries against pinned Tanzil text{suffix}')
    except (ValueError, OSError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__': main()
