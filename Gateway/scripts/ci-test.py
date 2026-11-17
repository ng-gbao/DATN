"""Run portable Gateway tests in a secret-free temporary copy, never systemd."""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from provision import provision

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reports', type=Path, default=ROOT/'.local/reports/isolated')
    parser.add_argument('--unit-only', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    reports = args.reports.resolve()
    reports.mkdir(parents=True, exist_ok=True, mode=0o700)
    broker = shutil.which('mosquitto') or str(ROOT/'.tools/mosquitto/usr/sbin/mosquitto')
    passwd = shutil.which('mosquitto_passwd') or str(ROOT/'.tools/mosquitto/usr/bin/mosquitto_passwd')
    with tempfile.TemporaryDirectory(prefix='datn-gateway-test-') as directory:
        sandbox = Path(directory)/'Gateway'
        sandbox.mkdir()
        # Explicit source allowlist. Never copy .local, .venv, .tools or runtime material.
        for name in ['src', 'scripts', 'tests', 'config']:
            shutil.copytree(ROOT/name, sandbox/name, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        for name in ['pyproject.toml', 'requirements.lock']:
            shutil.copyfile(ROOT/name, sandbox/name)
        shutil.copytree(ROOT.parent/'docs/contracts/m04', sandbox/'tests/fixtures/m04')
        local, server = free_port(), free_port()
        while local == server:
            server = free_port()
        provision(sandbox, local, server, Path(passwd))
        settings = dict(root=str(sandbox), local_port=local, server_port=server, broker=broker)
        (sandbox/'.local/isolated-tests.json').write_text(json.dumps(settings))
        command = [sys.executable, '-m', 'pytest', '-q', '-m', 'not systemd', '--tb=short',
                   '--junitxml='+str(reports/'junit.xml')]
        if args.unit_only:
            command.append('tests/unit')
        env = dict(os.environ, GW_TEST_ISOLATED=str(sandbox), GW_TEST_PASSWORD_TOOL=passwd,
                   PYTHONPYCACHEPREFIX=str(sandbox/'.local/cache/python'))
        # These may exist in an operator shell; tests use only newly generated credentials.
        for key in list(env):
            if key.startswith(('GW_LOCAL_MQTT_', 'GW_SERVER_MQTT_', 'DATN_MQTT_', 'GW_RUN_SYSTEMD')):
                env.pop(key)
        result = subprocess.run(command, cwd=sandbox, env=env)
        # Export only explicit, non-secret results; never logs, runtime configs or certs/keys.
        for path in (sandbox/'.local/reports').glob('stress-*'):
            if path.suffix in ['.json', '.csv']:
                shutil.copyfile(path, reports/path.name)
        return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
