import copy
import csv
import io
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile

import pytest
from tools import dataset


ROOT = Path(__file__).resolve().parents[1]
CSV_UTF8_TEXT_WITH_NUMERIC_SURAH_AYAH = (
    '44,34,76,1,1/2/2/2/3/1/4/1/5/2/6/2/7/2/8/2/9/2/10/2/11/2/12/2/13/2/14/2,'
    '1033,false,false,true,false,false,0,false,false,false')
NS = {'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
      'text': 'urn:oasis:names:tc:opendocument:xmlns:text:1.0',
      'office': 'urn:oasis:names:tc:opendocument:xmlns:office:1.0'}


@pytest.mark.skipif(shutil.which('libreoffice') is None,
                    reason='LibreOffice not installed; run the documented import proof separately')
@pytest.mark.parametrize('future_import', [False, True], ids=['current-data', 'future-entry'])
def test_libreoffice_utf8_import_preserves_text_numeric_coordinates_and_no_formulas(tmp_path, future_import):
    entries = dataset.load_entries(ROOT / 'data')
    if future_import:
        added = {'id': 'spreadsheet-future-verified', 'kind': 'pair', 'status': 'verified',
                 'sources': [{'id': 'future', 'type': 'book', 'ref': 'Future book', 'locator': 'p. 1'}],
                 'explanations': [{'source_id': 'future', 'ayahs': ['46:1', '114:6'],
                                   'quote': 'نص، "مقتبس"\nثانٍ', 'summary': 'يحتمل هذا الوجه.'}],
                 'members': [{'ayah': ayah, 'ranges': [[1, 1]], 'source_ids': ['future']}
                             for ayah in ('46:1', '114:6')]}
        candidate = copy.deepcopy(added)
        candidate.update(id='spreadsheet-future-candidate', status='candidate')
        entries.extend([added, candidate])
    dataset.build(entries, None, 8,
                  tmp_path / 'dist', tmp_path / 'export')
    source = tmp_path / 'export/mutashabihat.csv'
    expected = list(csv.reader(io.StringIO(source.read_text(encoding='utf-8-sig'), newline='')))
    out = tmp_path / 'ods'
    result = subprocess.run([
        'libreoffice', f'-env:UserInstallation={(tmp_path / "profile").as_uri()}',
        '--headless', f'--infilter=Text - txt - csv (StarCalc):{CSV_UTF8_TEXT_WITH_NUMERIC_SURAH_AYAH}',
        '--convert-to', 'ods', '--outdir', str(out), str(source),
    ], capture_output=True, timeout=60)
    assert result.returncode == 0, (result.stdout, result.stderr)
    with zipfile.ZipFile(out / 'mutashabihat.ods') as archive:
        xml = ET.fromstring(archive.read('content.xml'))
    actual = []
    column_count = len(expected[0])
    for row in xml.findall('.//table:table-row', NS):
        cells = []
        for cell in row.findall('table:table-cell', NS):
            text = '\n'.join(''.join(p.itertext()) for p in cell.findall('text:p', NS))
            value_type = cell.get(f'{{{NS["office"]}}}value-type')
            assert cell.get(f'{{{NS["table"]}}}formula') is None
            repeats = int(cell.get(f'{{{NS["table"]}}}number-columns-repeated', '1'))
            cells.extend([(text, value_type)] * min(repeats, column_count - len(cells)))
            if len(cells) == column_count:
                break
        actual.append(cells)
    expected_rows = 1 + sum(len(entry['members']) for entry in entries if entry['status'] == 'verified')
    assert len(actual) == len(expected) == expected_rows
    for index, (got, want) in enumerate(zip(actual, expected)):
        assert [text for text, _ in got] == want, index
        if index:
            assert got[2][1] == got[3][1] == 'float'
            assert all(kind in ('string', None) for col, (_, kind) in enumerate(got) if col not in (2, 3))
    print(f'SPREADSHEET_PROOF future_import={future_import} rows={expected_rows} '
          'content_types_no_formulas=passed')
