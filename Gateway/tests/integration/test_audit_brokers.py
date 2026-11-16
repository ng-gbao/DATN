"""Actual MQTT paths for F-02/F-03/F-06 and bounded storage failure."""
import json
import socket
import subprocess
import time
from pathlib import Path
import pytest
from gateway.mqtt import Forwarder
from scripts.node import payload
from tests.conftest import wait_for

@pytest.mark.parametrize('failure',['ca','hostname'])
def test_F02_forwarder_rejects_untrusted(config,credentials,monkeypatch,failure):
    section=config['server_mqtt']
    monkeypatch.setenv(section['username_env'],'gateway_server')
    monkeypatch.setenv(section['password_env'],credentials['gateway_server'])
    section['connect_timeout_seconds']=.4
    if failure=='ca':section['ca_cert_path']='.local/runtime/wrong-ca.crt'
    else:
        section['host']='wrong.invalid'
        original=socket.getaddrinfo
        def resolve(host,*args,**kwargs):return original('127.0.0.1' if host=='wrong.invalid' else host,*args,**kwargs)
        monkeypatch.setattr(socket,'getaddrinfo',resolve)
    forward=Forwarder(section)
    try:
        assert not forward.connection.ready.is_set()
        assert forward.connection.client._ssl_context.check_hostname
        assert forward(json.loads(payload()))=='FORWARD_FAILED'
        # The same configured client's synchronous connect proves a verification
        # failure, rather than accepting an unrelated timeout as TLS evidence.
        forward.connection.close()
        import ssl
        with pytest.raises(ssl.SSLCertVerificationError):
            forward.connection.client.connect(section['host'],section['port'])
    finally:forward.close()

def test_F03_exact_payload_and_broker_caps(harness):
    h=harness
    raw=payload()
    h.send('node_01',raw+b' '*(2048-len(raw)))
    wait_for(lambda:h.summary().get('forwarded_confirmed')==1)
    h.send('node_01',b'x'*2049)
    wait_for(lambda:h.summary().get('rejected_by_reason',{}).get('PAYLOAD_TOO_LARGE')==1)
    assert h.summary()['received']==2
    c=h.client('node_01')
    assert c.publish('node/node_01/data',b'x'*4097)=='FORWARDED_CONFIRMED'
    time.sleep(.4)
    assert h.summary()['received']==2 and len(h.received)==1
    c.client.publish('node/node_01/data',b'x'*8193,qos=1)
    time.sleep(.4)
    c.close()
    assert h.summary()['received']==2 and len(h.received)==1
    logs=subprocess.check_output(['journalctl','--user','-u','simugw-local','--since','1 minute ago','--no-pager'],text=True)
    assert 'oversize' in logs.lower()
    assert 'large' in logs.lower()
    assert h.summary()['ingress']['peak_queued_bytes']<=1048576

def test_F06_unavailable_start_and_recovery(harness):
    h=harness
    h.stop()
    subprocess.run(['systemctl','--user','stop','simugw-local'],check=True)
    offset=h.log.stat().st_size
    try:
        h.start()
        wait_for(lambda:h.summary().get('health',{}).get('status')=='degraded')
        assert not h.summary()['health']['local']['subscribed']
        assert '"outcome": "started"' not in h.log.read_text()[offset:]
        assert h.proc.poll() is None
    finally:subprocess.run(['systemctl','--user','start','simugw-local'],check=True)
    wait_for(lambda:h.summary().get('health',{}).get('status')=='ready',25)
    h.send('node_02',payload('node_02'))
    wait_for(lambda:h.summary().get('forwarded_confirmed')==1)
    assert len(h.received)==1
    subprocess.run(['systemctl','--user','stop','simugw-local'],check=True)
    try:wait_for(lambda:h.summary().get('health',{}).get('status')=='degraded')
    finally:subprocess.run(['systemctl','--user','start','simugw-local'],check=True)
    wait_for(lambda:h.summary().get('health',{}).get('status')=='ready',25)

def test_storage_budget_fails_explicitly(harness):
    h=harness
    h.stop()
    with h.file.open('a') as f:f.write('\n[storage]\nbudget_bytes=1024\n')
    # Existing SQLite is larger than this isolated test budget; no disk filling.
    h.handle=h.log.open('a')
    h.proc=subprocess.Popen(['scripts/run.sh','--config',str(h.file)],stdout=h.handle,stderr=subprocess.STDOUT)
    wait_for(lambda:h.proc.poll() is not None)
    assert h.proc.returncode!=0
    assert 'STORAGE_ERROR' in h.log.read_text()
    assert Path(h.config['replay']['sqlite_path']).exists()

def test_F06_systemd_current_invocation(credentials):
    # AT-22's historical-journal assertion is retained; add stronger evidence here.
    from gateway.mqtt import Connection
    import random
    subprocess.run(['systemctl','--user','start','simugw-processing'],check=True)
    try:
        invocation=subprocess.check_output(['systemctl','--user','show','simugw-processing','-p','InvocationID','--value'],text=True).strip()
        def journal():return subprocess.check_output(['journalctl','--user','_SYSTEMD_INVOCATION_ID='+invocation,'--no-pager'],text=True)
        await_ready=lambda:'"outcome": "subscribed"' in journal() and '"outcome": "ready"' in journal()
        wait_for(await_ready)
        c=Connection('127.0.0.1',1883,'node_01',credentials['node_01'])
        raw=payload(rng=random.Random(time.time_ns()))
        assert c.start()
        try:assert c.publish('node/node_01/data',raw)=='FORWARDED_CONFIRMED'
        finally:c.close()
        mid=json.loads(raw)['message_id']
        # Inspect the current invocation's selected profile (mock or DATN).
        from gateway.config import load
        pid=subprocess.check_output(['systemctl','--user','show','simugw-processing','-p','MainPID','--value'],text=True).strip()
        argv=Path(f'/proc/{pid}/cmdline').read_bytes().decode().split('\0')
        profile=argv[argv.index('--config')+1] if '--config' in argv else 'config/vm.toml'
        path=Path(load(profile)['logging']['log_path'])
        def forwarded():
            events=path.read_text().splitlines()
            return any(json.loads(line).get('message_id')==mid and json.loads(line).get('reason_code')=='FORWARDED_CONFIRMED' for line in events)
        wait_for(forwarded)
        target=Path('.local/reports/audit-fix/current-service-invocation.log')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text('InvocationID='+invocation+'\n'+journal())
    finally:subprocess.run(['systemctl','--user','stop','simugw-processing'],check=True)
