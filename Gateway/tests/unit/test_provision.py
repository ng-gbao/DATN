"""Provision only synthetic runtimes under pytest temporary directories."""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest
from scripts.provision import provision, REQUIRED


@pytest.fixture
def fresh_root(tmp_path):
    root = tmp_path/'fresh-clone'
    root.mkdir()
    shutil.copytree('config', root/'config')
    return root


def password_tool():
    # The isolated runner exports only the executable path, never credentials.
    return Path(os.environ.get('GW_TEST_PASSWORD_TOOL') or shutil.which('mosquitto_passwd') or
                Path.cwd()/'.tools/mosquitto/usr/bin/mosquitto_passwd')


def digest(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def test_fresh_clone_and_rerun_preserve_credentials_and_sqlite(fresh_root):
    root = fresh_root
    assert not (root/'.local').exists()
    assert provision(root, 31001, 31002, password_tool())
    runtime = root/'.local/runtime'
    assert all((runtime/name).is_file() for name in REQUIRED)
    assert (root/'.local').stat().st_mode & 0o777 == 0o700
    assert runtime.stat().st_mode & 0o777 == 0o700
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in runtime.iterdir())
    creds = json.loads((runtime/'credentials.json').read_text())
    assert len(set(creds.values())) == 5 and all(len(v) >= 32 for v in creds.values())
    assert not any(v in (runtime/'local.passwd').read_text() for v in creds.values())
    state = root/'.local/state';state.mkdir()
    with sqlite3.connect(state/'replay.sqlite3') as db:
        db.execute('CREATE TABLE outbox(payload TEXT)');db.execute("INSERT INTO outbox VALUES('retained')")
    before = digest(root)
    assert provision(root, 32001, 32002, password_tool()) is False
    assert digest(root) == before
    assert 'listener 31001 127.0.0.1' in (runtime/'local.conf').read_text()


def test_existing_state_survives_fresh_runtime_creation(fresh_root):
    state = fresh_root/'.local/state';state.mkdir(parents=True)
    (fresh_root/'.local').chmod(0o700)
    (state/'replay.sqlite3').write_bytes(b'pre-existing-state-sentinel')
    assert provision(fresh_root, password_tool=password_tool())
    assert (state/'replay.sqlite3').read_bytes() == b'pre-existing-state-sentinel'


def test_incomplete_runtime_refused(fresh_root):
    runtime = fresh_root/'.local/runtime';runtime.mkdir(parents=True)
    (runtime/'credentials.json').write_text('preserve-partial-evidence')
    before = digest(fresh_root)
    with pytest.raises(ValueError, match='Incomplete'):
        provision(fresh_root, password_tool=password_tool())
    assert digest(fresh_root) == before


def test_missing_dependency_does_not_publish_runtime(fresh_root):
    with pytest.raises(ValueError, match='Install'):
        provision(fresh_root, password_tool=fresh_root/'absent-password-tool')
    assert not (fresh_root/'.local/runtime').exists()


def test_failed_generation_is_atomic_and_retryable(fresh_root, monkeypatch):
    original = subprocess.run
    def fail(*args, **kwargs):
        raise subprocess.CalledProcessError(1, ['synthetic-failure'])
    monkeypatch.setattr(subprocess, 'run', fail)
    with pytest.raises(subprocess.CalledProcessError):
        provision(fresh_root, password_tool=password_tool())
    assert not (fresh_root/'.local/runtime').exists()
    assert not list((fresh_root/'.local').glob('.runtime-*'))
    monkeypatch.setattr(subprocess, 'run', original)
    assert provision(fresh_root, password_tool=password_tool())


@pytest.mark.parametrize('path', ['.local', '.local/runtime'])
def test_symlink_runtime_refused(fresh_root, tmp_path, path):
    outside=tmp_path/'outside';outside.mkdir()
    target=fresh_root/path;target.parent.mkdir(parents=True,exist_ok=True)
    target.symlink_to(outside,target_is_directory=True)
    with pytest.raises(ValueError, match='symlink'):
        provision(fresh_root, password_tool=password_tool())
    assert not list(outside.iterdir())


@pytest.mark.parametrize('local,server', [(1883,1883), (0,8883), (1883,65536)])
def test_invalid_ports_fail_before_preparing_runtime(fresh_root, local, server):
    with pytest.raises(ValueError):provision(fresh_root, local, server, password_tool())
    assert not (fresh_root/'.local').exists()
