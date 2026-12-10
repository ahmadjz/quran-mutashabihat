"""Read-only HTTP proof; production runs stay pending the deployment gate."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request


def get(url, method='GET'):
    request = urllib.request.Request(url, method=method)
    try: response = urllib.request.urlopen(request, timeout=30)
    except urllib.error.HTTPError as error: response = error
    with response: return response.status, response.headers, response.read()


def check(base, artifacts, old_version=None, smoke_vps=False):
    expected = json.loads((artifacts / 'version.json').read_text())
    version = expected['version']
    assert type(version) is int and 1 <= version <= 2147483647
    assert expected['url'] == f'releases/{version}/mutashabihat.json'
    base = base.rstrip('/') + '/'
    status, headers, raw = get(base + 'version.json')
    assert status == 200 and headers['Content-Type'] == 'application/json'
    assert headers['Cache-Control'] == 'no-store' and json.loads(raw) == expected
    metadata_size = len(raw)
    status, headers, body = get(base + 'version.json', 'HEAD')
    assert status == 200 and body == b'' and headers['Content-Type'] == 'application/json'
    assert headers['Cache-Control'] == 'no-store' and int(headers['Content-Length']) == metadata_size
    print(f'Anonymous version GET/HEAD: 200, application/json, no-store, version {version}', flush=True)
    url = base + expected['url']
    status, headers, body = get(url)
    assert status == 200 and headers['Content-Type'] == 'application/json'
    assert 'immutable' in headers['Cache-Control']
    assert body == (artifacts / 'mutashabihat.json').read_bytes()
    assert len(body) == expected['bytes'] and hashlib.sha256(body).hexdigest() == expected['sha256']
    assert json.loads(body)['version'] == version
    status, headers, head = get(url, 'HEAD')
    assert status == 200 and head == b'' and int(headers['Content-Length']) == len(body)
    assert headers['Content-Type'] == 'application/json'
    print(f'Dataset GET/HEAD: 200; {len(body)} bytes; SHA256 {expected["sha256"]} MATCH; embedded version {version}', flush=True)
    if old_version is not None:
        assert 1 <= old_version < version
        status, headers, raw = get(base + f'releases/{old_version}/mutashabihat.json')
        assert status == 200 and headers['Content-Type'] == 'application/json'
        assert json.loads(raw)['version'] == old_version
        print(f'Old release {old_version}: 200, retained', flush=True)
    else: print('Old production release: not run (no previous release specified)', flush=True)
    if smoke_vps:
        origin = urllib.parse.urlsplit(base)
        assert origin.scheme == 'https' and origin.netloc == 'mushaf.ahmadjz.tech'
        status, _, _ = get('https://mushaf.ahmadjz.tech/assets/assets/mushaf/pages.json')
        assert status == 401
        print('R56 signed-out mushaf asset: 401', flush=True)
        for host in ['ahmadjz.tech', 'tariq.ahmadjz.tech', 'sohba.ahmadjz.tech', 'visa.ahmadjz.tech', 'office.ahmadjz.tech']:
            assert get('https://' + host + '/')[0] == 200
            print(f'Other site {host}: 200', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True)
    parser.add_argument('--artifacts', type=Path, default=Path('dist'))
    parser.add_argument('--old-version', type=int)
    parser.add_argument('--smoke-vps', action='store_true')
    args = parser.parse_args()
    try: check(args.base, args.artifacts, args.old_version, args.smoke_vps)
    except (AssertionError, ValueError, OSError) as error: parser.exit(1, f'Live proof failed: {error}\n')
