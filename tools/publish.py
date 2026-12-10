"""Publish immutable releases, then atomically advance a fresh version pointer."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid

DESTINATION = '/srv/mushaf.ahmadjz.tech/web/mutashabihat'


def safe(path):
    path = Path(path).absolute()
    if '..' in path.parts:
        raise ValueError('Parent traversal is forbidden')
    for part in [*reversed(path.parents), path]:
        if part.is_symlink():
            raise ValueError(f'Symlink forbidden: {part}')
    return path


def inspect(source):
    source = safe(source)
    for name in ['version.json', 'mutashabihat.json']:
        if not safe(source / name).is_file():
            raise ValueError(f'Missing release artifact: {name}')
    meta = json.loads((source / 'version.json').read_text())
    raw = (source / 'mutashabihat.json').read_bytes()
    if not isinstance(meta, dict) or set(meta) != {'schema', 'version', 'url', 'sha256', 'bytes'}:
        raise ValueError('Invalid release manifest fields')
    version = meta['version']
    if type(version) is not int or not 1 <= version <= 2147483647 or type(meta['schema']) is not int or meta['schema'] != 1:
        raise ValueError('Invalid version/schema')
    if meta['url'] != f'releases/{version}/mutashabihat.json':
        raise ValueError('Noncanonical release URL')
    if (type(meta['bytes']) is not int or meta['bytes'] != len(raw)
            or not isinstance(meta['sha256'], str) or not re.fullmatch('[a-f0-9]{64}', meta['sha256'])
            or hashlib.sha256(raw).hexdigest() != meta['sha256']):
        raise ValueError('Release byte count or SHA-256 mismatch')
    payload = json.loads(raw)
    if (not isinstance(payload, dict) or type(payload.get('version')) is not int
            or payload['version'] != version or type(payload.get('schema')) is not int
            or payload['schema'] != 1 or not isinstance(payload.get('entries'), list)):
        raise ValueError('Release payload/manifest version mismatch')
    return meta, raw


def current(destination):
    pointer = safe(destination / 'version.json')
    if not pointer.exists(): return None
    meta = json.loads(pointer.read_text())
    if not isinstance(meta, dict) or type(meta.get('version')) is not int or not 1 <= meta['version'] <= 2147483647:
        raise ValueError('Invalid installed version')
    return meta['version']


def commit(stage, destination):
    destination, stage = safe(destination), safe(stage)
    if not destination.is_dir() or stage.parent != destination or not stage.name.startswith('.upload-'):
        raise ValueError('Stage must be directly inside the provisioned destination')
    lock = safe(destination / '.publish.lock')
    # O_NOFOLLOW also protects the final lock component at open time.
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, 'w') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        meta, raw = inspect(stage)  # Runs on the destination host, after transfer.
        previous = current(destination)
        if previous is not None and meta['version'] < previous:
            raise ValueError('Version regression refused')
        releases = safe(destination / 'releases'); releases.mkdir(exist_ok=True, mode=0o755)
        release = safe(releases / str(meta['version']))
        target = safe(release / 'mutashabihat.json')
        if release.exists():
            if not release.is_dir() or not target.is_file() or target.read_bytes() != raw:
                raise ValueError('Existing release version has different bytes')
        else:
            ready = stage / 'release'; ready.mkdir(mode=0o755)
            shutil.copyfile(stage / 'mutashabihat.json', ready / 'mutashabihat.json')
            os.chmod(ready / 'mutashabihat.json', 0o644)
            os.replace(ready, release)
        os.chmod(stage / 'version.json', 0o644)
        os.replace(stage / 'version.json', destination / 'version.json')
        print(f'Published version {meta["version"]}: {meta["bytes"]} bytes; SHA256 {meta["sha256"]}', flush=True)


def publish_local(source, destination):
    destination = safe(destination)
    if not destination.is_dir(): raise ValueError('Provision destination first')
    inspect(source)
    stage = Path(tempfile.mkdtemp(prefix='.upload-', dir=destination))
    os.chmod(stage, 0o755)
    try:
        for name in ['mutashabihat.json', 'version.json']:
            shutil.copyfile(Path(source) / name, stage / name)
        commit(stage, destination)
    finally: shutil.rmtree(stage)


def publish_remote(source):
    inspect(source)
    stage = DESTINATION + '/.upload-' + uuid.uuid4().hex
    # Fixed host/path: no arbitrary remote commands or destinations are accepted.
    subprocess.run(['ssh', 'vps', f'python3 - {stage}'], input=(
        'import pathlib,sys\np=pathlib.Path(sys.argv[1])\n'
        'if not p.parent.is_dir() or any(x.is_symlink() for x in [p,*p.parents]):\n'
        '    raise ValueError("Provision a regular destination first")\n'
        'p.mkdir(mode=0o755)\n'), text=True, check=True)
    subprocess.run(['rsync', '-a', '--partial', '--timeout=60', '--chmod=F644,D755',
        str(Path(source) / 'mutashabihat.json'), str(Path(source) / 'version.json'),
        str(Path(__file__).resolve()), f'vps:{stage}/'], check=True)
    print(f'Remote stage: {stage}', flush=True)
    command = f'python3 {stage}/publish.py _commit {stage} {DESTINATION}'
    subprocess.run(['ssh', 'vps', command], check=True)
    subprocess.run(['ssh', 'vps', f'rm -rf -- {stage}'], check=True)


def main():
    import sys
    if len(sys.argv) == 4 and sys.argv[1] == '_commit':
        commit(Path(sys.argv[2]), Path(sys.argv[3])); return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--local', type=Path); mode.add_argument('--after-gate', action='store_true')
    args = parser.parse_args()
    try:
        if args.local: publish_local(args.source, args.local)
        else: publish_remote(args.source)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__': main()
