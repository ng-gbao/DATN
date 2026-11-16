"""Monorepo tracked-path policy plus pinned, redacted Gitleaks content scans."""
import argparse
import hashlib
import io
import os
import platform
import re
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = '8.30.1'
CHECKSUMS = {
    'x86_64': ('x64', '551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb'),
    'aarch64': ('arm64', 'e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080'),
}
FORBIDDEN_DIRS = {'.local', '.venv', 'venv', '.tools', '__pycache__', '.pytest_cache',
                  '.ruff_cache', 'secrets', 'credentials', 'work', 'backups', 'node_modules'}


def forbidden(path):
    parts = Path(path).parts
    name = parts[-1].lower()
    return (any(p in FORBIDDEN_DIRS for p in parts) or
            ((name == '.env' or name.startswith('.env.') or name.endswith('.env')) and not name.endswith('.example')) or
            bool(re.search(r'\.(?:key|pem|p12|pfx|sqlite[^/]*|db(?:-wal|-shm)?|log|jsonl|tar|tar\.gz|tgz)$', name)) or
            name in {'credentials.json', 'id_rsa', 'id_ed25519'})


def scanner(directory):
    arch, digest = CHECKSUMS[platform.machine()]
    override = os.environ.get('GITLEAKS_BIN')
    target = Path(override) if override else directory/'gitleaks'
    if not target.exists():
        data = urllib.request.urlopen(
            f'https://github.com/gitleaks/gitleaks/releases/download/v{VERSION}/gitleaks_{VERSION}_linux_{arch}.tar.gz', timeout=60).read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise RuntimeError('Gitleaks archive checksum mismatch')
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
            target.write_bytes(archive.extractfile('gitleaks').read())
        target.chmod(0o700)
    actual = subprocess.check_output([str(target), 'version'], text=True).strip()
    if actual != VERSION:
        raise RuntimeError('Unexpected scanner version')
    return target


def scan(binary, args, **kwargs):
    # No secret-bearing snippets, even on detection. Only return codes leave this helper.
    return subprocess.run([str(binary), *args, '--no-banner', '--redact=100', '--log-level', 'error'],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kwargs).returncode


def self_test(binary):
    assert forbidden('Gateway/.local/state/replay.sqlite3-wal')
    assert forbidden('Server/.env.production')
    assert forbidden('Node/private.key')
    assert not forbidden('Server/.env.example')
    assert not forbidden('Gateway/config/datn-server.toml')
    # A nonfunctional, newly generated token-shaped canary; never stored in the repository.
    import secrets
    canary = 'ghp_' + secrets.token_hex(18)
    result = scan(binary, ['stdin'], input=f'api_token = "{canary}"\n', text=True)
    if result != 1:
        raise RuntimeError('Synthetic content-detection regression failed')
    if scan(binary, ['stdin'], input='safe_configuration = true\n', text=True) != 0:
        raise RuntimeError('Safe-content regression failed')
    print('PASS: forbidden paths and synthetic content canary detected; safe examples accepted')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--staged', action='store_true', help='Scan actual index diff before commit')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    paths = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')[:-1]
    bad = [p for p in paths if forbidden(p)]
    if bad:
        print('FAIL: forbidden tracked runtime/private paths:')
        for path in bad:
            print(path)
        return 1
    with tempfile.TemporaryDirectory(prefix='datn-security-') as directory:
        binary = scanner(Path(directory))
        if args.self_test:
            self_test(binary)
        command = ['git', '--pre-commit', '--staged', str(ROOT)] if args.staged else ['git', '--log-opts=--all', str(ROOT)]
        result = scan(binary, command)
        if result:
            print('FAIL: content scan detected a secret or could not complete; inspect locally with redaction')
            return result
    print(f'PASS: {len(paths)} tracked paths; Gitleaks {VERSION}; '+('staged diff' if args.staged else 'all reachable history')+' clean')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
