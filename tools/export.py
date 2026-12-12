"""Portable serializers. App serialization stays in dataset.py."""

import copy
import csv
import io
import json
from pathlib import Path


SCHEMA = Path(__file__).resolve().parents[1] / 'export/schema.json'
COLUMNS = ['entry_id', 'kind', 'surah', 'ayah', 'ayah_text_uthmani',
           'ayah_text_plain', 'similar_words', 'differing_words', 'sources',
           'note', 'word_ranges', 'diff_ranges', 'text_source']
TITLES = {'durra': 'درة التنزيل', 'burhan': 'البرهان', 'milak': 'ملاك التأويل',
          'owner': 'Memorizer'}
ATTRIBUTION = ('Quran text: Tanzil Uthmani 1.1 / Simple Clean 1.1, tanzil.net, '
               'CC BY 3.0, unchanged; see LICENSE-TANZIL.txt')


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')


def word_records(ayah, ranges, corpus):
    return [{'id': f'{ayah}:{w}', 'word': w, 'tokens': list(corpus.cells[ayah][w])}
            for lo, hi in ranges for w in range(lo, hi + 1)]


def phrase(ayah, ranges, corpus):
    return ' … '.join(' '.join(t for w in range(lo, hi + 1) for t in corpus.cells[ayah][w])
                      for lo, hi in ranges)


def ranges_text(ranges):
    return ';'.join(f'{lo}-{hi}' for lo, hi in ranges)


def csv_bytes(rows, notices):
    # Rows are shared by the combined/per-surah views; change only this file's copy.
    rows = list(rows)
    if rows:
        # A closing reference keeps each notice's final newline inside the cell;
        # Calc otherwise discards a newline at the very end of an imported cell.
        rows[0] = {**rows[0], 'text_source': rows[0]['text_source'] + '\n\n' + notices
                  + 'See LICENSE-TANZIL.txt.'}
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=COLUMNS, lineterminator='\r\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8-sig')


def artifacts(entries, corpus, version):
    enriched, rows, per_surah = [], [], {}
    for entry in entries:
        item = copy.deepcopy(entry)
        owner = min(int(m['ayah'].split(':')[0]) for m in entry['members'])
        for member in item['members']:
            ayah = member['ayah']
            member['ayah_text_uthmani'] = corpus.uthmani[ayah]
            member['ayah_text_plain'] = corpus.plain[ayah]
            member['passage_words'] = word_records(ayah, member['ranges'], corpus)
            if 'diff' in member:
                member['differing_words'] = word_records(ayah, member['diff'], corpus)
            support = set(member['source_ids']) | set(member.get('diff_source_ids', []))
            sources = ' | '.join(f'{TITLES.get(s["id"], s["ref"])} — {s["locator"]}'
                                 for s in entry['sources'] if s['id'] in support)
            surah, number = map(int, ayah.split(':'))
            row = dict(zip(COLUMNS, [
                entry['id'], entry['kind'], surah, number, corpus.uthmani[ayah], corpus.plain[ayah],
                phrase(ayah, member['ranges'], corpus), phrase(ayah, member.get('diff', []), corpus),
                sources, entry.get('note', ''), ranges_text(member['ranges']),
                ranges_text(member.get('diff', [])), ATTRIBUTION,
            ]))
            rows.append(row)
            per_surah.setdefault(owner, []).append(row)
        enriched.append(item)
    payload = {'schema': 'mutashabihat-portable-v1', 'version': version,
               'word_system': 'qul-v4-hafs', 'tanzil': corpus.provenance, 'entries': enriched}
    notices = '\n'.join(corpus.provenance[key]['notice'] for key in ('uthmani', 'plain'))
    notice = ('Quran text: Tanzil Project, https://tanzil.net\n'
              'CC BY 3.0: https://creativecommons.org/licenses/by/3.0/\n'
              'The Quran text is unchanged. The notices below apply to its copies and excerpts.\n\n'
              + notices)
    files = {'mutashabihat.json': encode(payload), 'mutashabihat.csv': csv_bytes(rows, notices),
             'LICENSE-TANZIL.txt': notice.encode('utf-8'), 'schema.json': SCHEMA.read_bytes()}
    files.update({f'csv/{surah:03}.csv': csv_bytes(part, notices) for surah, part in sorted(per_surah.items())})
    oversized = [(name, len(raw)) for name, raw in files.items()
                 if name.startswith('csv/') and len(raw) >= 512_000]
    if oversized:
        raise ValueError(f'Per-surah CSV exceeds GitHub table limit (no rows truncated): {oversized}')
    return files


def write(files, output):
    output = Path(output)
    for name, raw in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    # Remove only obsolete generated tables, so removed entries cannot linger.
    for path in (output / 'csv').glob('[0-9][0-9][0-9].csv'):
        if str(path.relative_to(output)) not in files:
            path.unlink()
