import concurrent.futures
import hashlib
import http.server
import json
from pathlib import Path
import shutil
import subprocess
import sys
import threading

import pytest
from tools import publish


def artifact(root, version, suffix=''):
    root.mkdir()
    raw = json.dumps({'schema': 1, 'version': version, 'entries': [], 'note': suffix}).encode()
    (root / 'mutashabihat.json').write_bytes(raw)
    (root / 'version.json').write_text(json.dumps({'schema': 1, 'version': version,
        'url': f'releases/{version}/mutashabihat.json', 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}))
    return root


def test_integrity_immutable_regression_and_retry(tmp_path):
    dest = tmp_path / 'served'; dest.mkdir()
    one = artifact(tmp_path / 'one', 1)
    publish.publish_local(one, dest); publish.publish_local(one, dest)
    old = (dest / 'version.json').read_bytes()
    changed = artifact(tmp_path / 'changed', 1, 'different')
    with pytest.raises(ValueError): publish.publish_local(changed, dest)
    two = artifact(tmp_path / 'two', 2)
    (two / 'mutashabihat.json').write_bytes(b'partial')
    with pytest.raises(ValueError): publish.publish_local(two, dest)
    assert (dest / 'version.json').read_bytes() == old
    two = artifact(tmp_path / 'two-good', 2)
    publish.publish_local(two, dest)
    with pytest.raises(ValueError): publish.publish_local(one, dest)
    assert (dest / 'releases/1/mutashabihat.json').read_bytes() == (one / 'mutashabihat.json').read_bytes()


def test_interrupted_remote_stage_cannot_replace_pointer(tmp_path):
    dest = tmp_path / 'served'; dest.mkdir()
    publish.publish_local(artifact(tmp_path / 'one', 1), dest)
    old = (dest / 'version.json').read_bytes()
    stage = dest / '.upload-interrupted'; stage.mkdir()
    two = artifact(tmp_path / 'two', 2)
    (stage / 'version.json').write_bytes((two / 'version.json').read_bytes())
    (stage / 'mutashabihat.json').write_bytes(b'incomplete-transfer')
    with pytest.raises(ValueError): publish.commit(stage, dest)
    assert (dest / 'version.json').read_bytes() == old
    assert not (dest / 'releases/2').exists()
    # A crash after release install but before pointer replacement is recoverable.
    release = dest / 'releases/2'; release.mkdir()
    (release / 'mutashabihat.json').write_bytes((two / 'mutashabihat.json').read_bytes())
    publish.publish_local(two, dest)
    assert json.loads((dest / 'version.json').read_text())['version'] == 2


@pytest.mark.parametrize('versions', [(1, 2), (2, 1), (3, 3)])
def test_concurrent_publishers_are_serialized(tmp_path, monkeypatch, versions):
    dest = tmp_path / 'served'; dest.mkdir()
    sources = [artifact(tmp_path / f'publisher-{n}', v, str(n))
               for n, v in enumerate(versions)]
    first_inside = threading.Event()
    release_first = threading.Event()
    real_current, real_flock = publish.current, publish.fcntl.flock

    def pause_first(destination):
        # current() is inside the critical section, after lock acquisition.
        if not first_inside.is_set():
            first_inside.set()
            assert release_first.wait(10), 'First publisher was not released'
        return real_current(destination)

    def nonblocking_lock(stream, operation):
        # A competing acquisition must fail while the first publisher is paused.
        return real_flock(stream, operation | publish.fcntl.LOCK_NB)

    monkeypatch.setattr(publish, 'current', pause_first)
    monkeypatch.setattr(publish.fcntl, 'flock', nonblocking_lock)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        first = pool.submit(publish.publish_local, sources[0], dest)
        try:
            assert first_inside.wait(10), 'First publisher did not enter the critical section'
            competing = pool.submit(publish.publish_local, sources[1], dest)
            with pytest.raises(BlockingIOError):
                competing.result(timeout=10)
        finally:
            release_first.set()
        first.result(timeout=10)

    # Once the lock is released, a newer release succeeds; older or conflicting
    # same-version bytes are refused, leaving the first release intact.
    if versions[1] > versions[0]:
        publish.publish_local(sources[1], dest)
    else:
        with pytest.raises(ValueError): publish.publish_local(sources[1], dest)
    assert json.loads((dest / 'version.json').read_text())['version'] == max(versions)
    assert (dest / f'releases/{versions[0]}/mutashabihat.json').read_bytes() == (
        sources[0] / 'mutashabihat.json').read_bytes()


def test_symlink_and_invalid_version_rejected(tmp_path):
    dest = tmp_path / 'served'; dest.mkdir()
    source = artifact(tmp_path / 'one', 1)
    link = tmp_path / 'link'; link.symlink_to(dest, target_is_directory=True)
    with pytest.raises(ValueError): publish.publish_local(source, link)
    meta = json.loads((source / 'version.json').read_text()); meta['version'] = True
    (source / 'version.json').write_text(json.dumps(meta))
    with pytest.raises(ValueError): publish.publish_local(source, dest)


def test_remote_transport_and_remote_byte_verification(tmp_path, monkeypatch):
    dest = tmp_path / 'served'; dest.mkdir()
    source = artifact(tmp_path / 'one', 1)
    monkeypatch.setattr(publish, 'DESTINATION', str(dest))
    real_run = subprocess.run
    corrupt = False
    def transport(args, **kwargs):
        # Execute the exact SSH command/stdin locally; no SSH or network is invoked.
        if args[0] == 'ssh':
            return real_run(['bash', '-c', ' '.join(args[2:])], **kwargs)
        assert args[0] == 'rsync'
        stage = Path(args[-1].removeprefix('vps:'))
        for file in args[-4:-1]: shutil.copyfile(file, stage / Path(file).name)
        if corrupt: (stage / 'mutashabihat.json').write_bytes(b'transfer-corrupted')
    monkeypatch.setattr(publish.subprocess, 'run', transport)
    publish.publish_remote(source)
    old = (dest / 'version.json').read_bytes()
    corrupt = True
    with pytest.raises(subprocess.CalledProcessError):
        publish.publish_remote(artifact(tmp_path / 'two', 2))
    assert (dest / 'version.json').read_bytes() == old


def test_live_check_command_against_local_release_and_retained_old(tmp_path):
    dest = tmp_path / 'served'; dest.mkdir()
    one = artifact(tmp_path / 'one', 1); two = artifact(tmp_path / 'two', 2)
    publish.publish_local(one, dest); publish.publish_local(two, dest)
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self): self.respond(False)
        def do_HEAD(self): self.respond(True)
        def respond(self, head):
            path = dest / self.path.removeprefix('/datasets/mutashabihat/')
            raw = path.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Cache-Control', 'no-store' if path.name == 'version.json' else 'public, max-age=31536000, immutable')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            if not head: self.wfile.write(raw)
        def log_message(self, *args): pass
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever); thread.start()
    try:
        result = subprocess.run([sys.executable, str(Path(publish.__file__).with_name('check_live.py')),
            '--base', f'http://127.0.0.1:{server.server_port}/datasets/mutashabihat/',
            '--artifacts', str(two), '--old-version', '1'], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert 'SHA256' in result.stdout and 'Old release 1: 200' in result.stdout
    finally: server.shutdown(); thread.join(); server.server_close()
