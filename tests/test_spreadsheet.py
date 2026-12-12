"""Optional application proof; ordinary CSV round-trip tests need no office suite."""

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
# UTF-8, comma, double quote; C/D numeric, every other column text;
# special-number/scientific-notation detection and formula import disabled.
IMPORT_OPTIONS = ('44,34,76,1,1/2/2/2/3/1/4/1/5/2/6/2/7/2/8/2/9/2/10/2/11/2/12/2/13/2,'
                  '1033,false,false,true,false,false,0,false,false,false')
NS = {'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
      'text': 'urn:oasis:names:tc:opendocument:xmlns:text:1.0',
      'office': 'urn:oasis:names:tc:opendocument:xmlns:office:1.0'}


@pytest.mark.skipif(shutil.which('libreoffice') is None,
                    reason='LibreOffice not installed; run the documented import proof separately')
def test_libreoffice_import_preserves_every_cell(tmp_path):
    dataset.build(dataset.load_entries(ROOT / 'data'), None, 7,
                  tmp_path / 'dist', tmp_path / 'export')
    source = tmp_path / 'export/mutashabihat.csv'
    expected = list(csv.reader(io.StringIO(source.read_text(encoding='utf-8-sig'), newline='')))
    out = tmp_path / 'ods'
    result = subprocess.run([
        'libreoffice', f'-env:UserInstallation={(tmp_path / "profile").as_uri()}',
        '--headless', f'--infilter=Text - txt - csv (StarCalc):{IMPORT_OPTIONS}',
        '--convert-to', 'ods', '--outdir', str(out), str(source),
    ], capture_output=True, timeout=60)
    assert result.returncode == 0, (result.stdout, result.stderr)
    with zipfile.ZipFile(out / 'mutashabihat.ods') as archive:
        xml = ET.fromstring(archive.read('content.xml'))
    actual = []
    for row in xml.findall('.//table:table-row', NS):
        cells = []
        for cell in row.findall('table:table-cell', NS):
            text = '\n'.join(''.join(p.itertext()) for p in cell.findall('text:p', NS))
            value_type = cell.get(f'{{{NS["office"]}}}value-type')
            assert cell.get(f'{{{NS["table"]}}}formula') is None
            repeats = int(cell.get(f'{{{NS["table"]}}}number-columns-repeated', '1'))
            cells.extend([(text, value_type)] * min(repeats, 13 - len(cells)))
            if len(cells) == 13:
                break
        actual.append(cells)
    assert len(actual) == len(expected) == 2153
    for index, (got, want) in enumerate(zip(actual, expected)):
        assert [text for text, _ in got] == want, index
        if index:
            assert got[2][1] == got[3][1] == 'float'
            assert all(kind in ('string', None) for col, (_, kind) in enumerate(got) if col not in (2, 3))
