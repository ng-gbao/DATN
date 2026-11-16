"""Exercise fresh deployment-template selection without Docker or real keys."""
import subprocess
from pathlib import Path

import pytest
from scripts import provision


@pytest.mark.parametrize('deployment,port', [('standalone','8883'), ('cohosted','8884')])
def test_fresh_profile_and_rerun_preservation(tmp_path, monkeypatch, deployment, port):
    source = provision.ROOT
    for name in ['.env.example', '.env.cohosted.example']:
        (tmp_path/name).write_bytes((source/name).read_bytes())
    monkeypatch.setattr(provision, 'ROOT', tmp_path)
    monkeypatch.setattr('sys.argv', ['provision.py', '--deployment', deployment])

    def fake_openssl(*args):
        for flag in ['-keyout', '-out']:
            if flag in args:
                Path(args[args.index(flag)+1]).write_text('synthetic-fixture-material')

    monkeypatch.setattr(provision, 'run', fake_openssl)
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a, 0, 'synthetic-hash\n'))
    provision.main()
    values = dict(line.split('=',1) for line in (tmp_path/'.env').read_text().splitlines()
                  if line and not line.startswith('#'))
    assert values['MQTT_PORT'] == port
    assert values['MQTT_BIND_ADDRESS'] == '127.0.0.1'
    before = {p.name:p.read_bytes() for p in (tmp_path/'secrets').iterdir()}
    with pytest.raises(SystemExit) as error:
        provision.main()
    assert error.value.code == 2
    assert {p.name:p.read_bytes() for p in (tmp_path/'secrets').iterdir()} == before
