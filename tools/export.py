import copy
import csv
import io
import json
import re
from pathlib import Path


SCHEMA = Path(__file__).resolve().parents[1] / 'export/schema.json'
COLUMNS = ['entry_id', 'kind', 'surah', 'ayah', 'ayah_text_uthmani',
           'ayah_text_plain', 'similar_words', 'differing_words', 'sources',
           'note', 'word_ranges', 'diff_ranges', 'text_source', 'explanations']
TITLES = {'durra': 'درة التنزيل', 'burhan': 'البرهان', 'milak': 'ملاك التأويل',
          'owner': 'Memorizer'}
ATTRIBUTION = ('Quran text: Tanzil Uthmani 1.1 / Simple Clean 1.1, tanzil.net, '
               'CC BY 3.0, unchanged; see LICENSE-TANZIL.txt')
CALC_NOTICE_FINAL_NEWLINE_GUARD = 'See LICENSE-TANZIL.txt.'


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


def csv_bytes(rows, notices, *, header=True):
    file_rows = list(rows)
    if file_rows and notices is not None:
        file_rows[0] = {**file_rows[0], 'text_source': file_rows[0]['text_source'] + '\n\n' + notices
                       + CALC_NOTICE_FINAL_NEWLINE_GUARD}
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=COLUMNS, lineterminator='\r\n')
    if header:
        writer.writeheader()
    writer.writerows(file_rows)
    return stream.getvalue().encode('utf-8-sig' if header else 'utf-8')


CSV_LIMIT = 512_000
GENERATED_TABLE = re.compile(r'[0-9]{3}(?:-[0-9]{2,})?\.csv')


def shard_tables(surah, rows, notices):
    part, size, chunks = [], 0, []
    for row in rows:
        ordinary = len(csv_bytes([row], None, header=False))
        if part and size + ordinary >= CSV_LIMIT:
            chunks.append(csv_bytes(part, notices))
            part = []
        size = size + ordinary if part else len(csv_bytes([row], notices))
        if size >= CSV_LIMIT:
            raise ValueError(f'Per-surah CSV row exceeds GitHub table limit (no rows truncated): {surah}, {size} bytes')
        part.append(row)
    if part:
        chunks.append(csv_bytes(part, notices))
    if len(chunks) == 1:
        yield f'csv/{surah:03}.csv', chunks[0]
    else:
        width = max(2, len(str(len(chunks))))
        for number, chunk in enumerate(chunks, 1):
            yield f'csv/{surah:03}-{number:0{width}}.csv', chunk



def artifacts(entries, corpus, version):
    enriched, rows, per_surah = [], [], {}
    for entry in entries:
        item = copy.deepcopy(entry)
        explanations = {}
        citations = {source['id']: source for source in entry['sources']}
        for explanation in entry.get('explanations', []):
            source = citations[explanation['source_id']]
            title = TITLES.get(source['id'], source['ref'])
            scope = '، '.join(explanation['ayahs'])
            block = (f"{title} — {source['locator']} ({scope})\n"
                     f"نص المؤلف: {explanation['quote']}\n"
                     f"ملخص بالذكاء الاصطناعي: {explanation['summary']}")
            for ayah in explanation['ayahs']:
                explanations.setdefault(ayah, []).append(block)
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
                ranges_text(member.get('diff', [])), ATTRIBUTION, '\n\n'.join(explanations.get(ayah, [])),
            ]))
            rows.append(row)
            per_surah.setdefault(owner, []).append(row)
        enriched.append(item)
    payload = {'schema': 'mutashabihat-portable-v2', 'version': version,
               'word_system': 'qul-v4-hafs', 'tanzil': corpus.provenance, 'entries': enriched}
    notices = '\n'.join(corpus.provenance[key]['notice'] for key in ('uthmani', 'plain'))
    notice = ('Quran text: Tanzil Project, https://tanzil.net\n'
              'CC BY 3.0: https://creativecommons.org/licenses/by/3.0/\n'
              'The Quran text is unchanged. The notices below apply to its copies and excerpts.\n\n'
              + notices)
    files = {'mutashabihat.json': encode(payload), 'mutashabihat.csv': csv_bytes(rows, notices),
             'LICENSE-TANZIL.txt': notice.encode('utf-8'), 'schema.json': SCHEMA.read_bytes()}
    for surah, part in sorted(per_surah.items()):
        files.update(shard_tables(surah, part, notices))
    return files


def write(files, output):
    output = Path(output)
    for name, raw in files.items():
        path = output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    for generated_table in (output / 'csv').glob('*.csv'):
        if GENERATED_TABLE.fullmatch(generated_table.name) and str(generated_table.relative_to(output)) not in files:
            generated_table.unlink()
