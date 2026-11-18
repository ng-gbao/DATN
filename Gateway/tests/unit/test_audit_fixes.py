"""Targeted audit regression coverage; SRS FR-04/06/07/08/09/10/11."""
import json
import ssl
import pytest
from gateway.config import load, server_tls
from gateway.mqtt import Forwarder

@pytest.mark.parametrize('value', [False, 'true', 1, None])
def test_F02_strict_tls_boolean(config, value):
    config['server_mqtt']['tls_enabled'] = value
    with pytest.raises(ValueError, match='mandatory'):
        Forwarder(config['server_mqtt'])

@pytest.mark.parametrize('ca', ['', None, '/no/such/ca.crt'])
def test_F02_missing_ca(config, tmp_path, ca):
    config['server_mqtt']['ca_cert_path'] = ca
    with pytest.raises((ValueError, OSError)):
        Forwarder(config['server_mqtt'])
    path = tmp_path/'missing-ca.toml'
    path.write_text('[server_mqtt]\nca_cert_path = '+json.dumps(ca or '')+'\n')
    with pytest.raises((ValueError, OSError)):
        load(path)

def test_F02_explicit_system_trust(config):
    section = config['server_mqtt']
    section.update(tls_trust='system', ca_cert_path='')
    ctx = server_tls(section)
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname
    # OpenSSL loads capath roots lazily; an empty pre-handshake store is valid.
    paths = ssl.get_default_verify_paths()
    assert paths.cafile or paths.capath

from gateway.processing import Processor
from scripts.node import payload
from datetime import datetime, timezone

@pytest.mark.parametrize('stamp,valid', [
    ('2026-11-11T09:00:00Z', True), ('2026-11-11T09:00:00.123456Z', True),
    ('2026-11-11T09:00:00.1Z', True), ('20261111T090000Z', False),
    ('2026-W46-3T09:00:00Z', False), ('2026-11-11 09:00:00Z', False),
    ('2026-11-11t09:00:00z', False), ('2026-11-11T09:00Z', False),
    ('2026-11-11T09:00:00+00:00', False), ('2026-11-11T09:00:00,1Z', False),
    ('2026-02-30T09:00:00Z', False), ('2026-11-11T24:00:00Z', False),
    ('2026-11-11T09:00:60Z', False), ('2026-11-11T09:00:00Z\n', False),
])
def test_F01_utc_contract(config, stamp, valid):
    now = datetime(2026,11,11,9,tzinfo=timezone.utc).timestamp()
    p = Processor(config, lambda d:'FORWARDED_CONFIRMED', wall=lambda:now)
    try:
        data = json.loads(payload()); data['timestamp'] = stamp
        assert p.process('node/node_01/data', json.dumps(data).encode()) == ('FORWARDED_CONFIRMED' if valid else 'SCHEMA_INVALID')
    finally:
        p.close()

from gateway.ingress import Ingress
from types import SimpleNamespace
import queue

def test_F03_queue_bytes_burst_and_oversize():
    q = Ingress(2048, 5000, 1000)
    msg = SimpleNamespace(topic='node/node_01/data', payload=b'x'*2048, qos=1, retain=False)
    assert q.put(msg) and q.put(msg)
    assert not q.put(msg)
    assert not q.put(SimpleNamespace(topic=msg.topic, payload=b'x'*2049, qos=1, retain=False))
    assert q.summary()['peak_queued_bytes'] <= 5000
    assert q.rejected() == {'INGRESS_QUEUE_FULL':1, 'PAYLOAD_TOO_LARGE':1}
    assert q.rejected() == {}
    assert q.get() == (msg.topic,msg.payload,1,False)
    assert q.put(msg)
    q.get(); q.get()
    assert q.summary()['queued_bytes'] == 0
    with pytest.raises(queue.Empty): q.get(timeout=0)

def test_F03_queue_count_and_accounting(config):
    q = Ingress(2048, 100000, 1)
    msg = SimpleNamespace(topic='node/node_01/data', payload=b'{', qos=1, retain=False)
    assert q.put(msg)
    for _ in range(10000): assert not q.put(msg)
    p = Processor(config, lambda d:pytest.fail('Rejected ingress forwarded'))
    try:
        for reason,count in q.rejected().items(): p.reject_ingress(reason,count)
        p.process(*q.get())
        assert p.summary()['received'] == 10001
        assert p.summary()['rejected_by_reason'] == {'INGRESS_QUEUE_FULL':10000, 'INVALID_JSON':1}
    finally:p.close()

from gateway.mqtt import Connection
import paho.mqtt.client as mqtt

class Code:
    def __init__(self, failure=False): self.is_failure=failure
    def __str__(self): return 'test reason'

def test_F06_suback_and_disconnect():
    c=Connection('127.0.0.1',1883,topic='node/+/data')
    fake=SimpleNamespace(subscribe=lambda *a,**k:(mqtt.MQTT_ERR_SUCCESS,7))
    c._connect(fake,None,None,Code(),None)
    assert c.connected.is_set() and not c.ready.is_set()
    c._subscribed(fake,None,6,[Code()],None)
    assert not c.ready.is_set()
    c._subscribed(fake,None,7,[Code(True)],None)
    assert not c.ready.is_set() and c.reason=='SUBSCRIBE_DENIED'
    c._subscribed(fake,None,7,[Code()],None)
    assert c.status()['subscribed']
    c._disconnected(fake,None,None,'lost',None)
    assert not c.status()['ready'] and not c.status()['connected']
    c._connect(fake,None,None,Code(),None)
    c._subscribed(fake,None,7,[Code()],None)
    assert c.ready.is_set()

def test_F06_subscribe_error_and_auth_failure():
    c=Connection('127.0.0.1',1883,topic='node/+/data')
    fake=SimpleNamespace(subscribe=lambda *a,**k:(mqtt.MQTT_ERR_NO_CONN,None))
    c._connect(fake,None,None,Code(),None)
    assert not c.ready.is_set() and c.reason=='SUBSCRIBE_FAILED'
    c._failed(fake,None)
    assert not c.status()['connected']
    c._connect(fake,None,None,Code(True),None)
    assert not c.ready.is_set()

from gateway.eventlog import EventLog
import errno
import sqlite3
from pathlib import Path

def test_F07_rotation_and_retention(tmp_path):
    log=EventLog(dict(log_path=str(tmp_path/'gateway.jsonl'),max_bytes=1024,backup_count=3))
    try:
        for i in range(120):
            log.write(json.dumps(dict(index=i,reason_code='INVALID_JSON',padding='x'*100))+'\n')
        files=list(tmp_path.glob('gateway.jsonl*'))
        assert len(files)==4
        assert all(p.stat().st_size<=1024 for p in files)
        records=[json.loads(l) for p in files for l in p.read_text().splitlines()]
        assert max(r['index'] for r in records)==119
        assert min(r['index'] for r in records)>0
    finally:log.close()

def test_F07_aggregation_exact_counters(config):
    now=[0.]
    p=Processor(config,lambda d:'FORWARDED_CONFIRMED',clock=lambda:now[0])
    try:
        for _ in range(1000): p.reject_ingress('INGRESS_QUEUE_FULL',1)
        assert p.summary()['received']==1000
        assert p.summary()['rejected_by_reason']=={'INGRESS_QUEUE_FULL':1000}
        assert Path(config['logging']['log_path']).stat().st_size==0
        now[0]=1
        p.log.flush_pending()
        records=[json.loads(l) for l in Path(config['logging']['log_path']).read_text().splitlines()]
        assert len(records)==1 and records[0]['count']==1000
    finally:p.close()

@pytest.mark.parametrize('settings',[dict(max_bytes=4194304,backup_count=8),dict(max_bytes=0,backup_count=7),dict(max_bytes=1024,backup_count=0)])
def test_F07_bad_budget(tmp_path,settings):
    with pytest.raises(ValueError): EventLog(dict(log_path=str(tmp_path/'gateway.jsonl'),**settings))

def test_storage_log_write_failure(config,monkeypatch):
    p=Processor(config,lambda d:pytest.fail('Forwarded after failed evidence write'))
    def fail(*args):raise OSError(errno.ENOSPC,'isolated injected disk full')
    monkeypatch.setattr(p.log.handler.stream,'write',fail)
    try:
        with pytest.raises(OSError) as error:p.process('node/node_01/data',payload())
        assert error.value.errno==errno.ENOSPC
        assert p.summary()['forwarded_confirmed']==0
    finally:p.close()

def test_storage_sqlite_full_retains_replay(config):
    p=Processor(config,lambda d:'FORWARDED_CONFIRMED')
    raw=payload()
    try:
        assert p.process('node/node_01/data',raw)=='FORWARDED_CONFIRMED'
        db=p.replay.db
        pages=db.execute('PRAGMA page_count').fetchone()[0]
        db.execute(f'PRAGMA max_page_count={pages}')
        with pytest.raises(sqlite3.OperationalError,match='full'):
            with db:db.execute('CREATE TABLE bounded_failure AS SELECT zeroblob(65536)')
        assert p.process('node/node_01/data',raw)=='REPLAY_DETECTED'
    finally:p.close()

@pytest.mark.parametrize('name,size',[('gateway.jsonl',1025),('gateway.jsonl.4',20)])
def test_F07_legacy_evidence_preserved(tmp_path,name,size):
    path=tmp_path/name
    path.write_bytes(b'x'*size)
    before=path.read_bytes()
    with pytest.raises(ValueError,match='Archive legacy logs'):
        EventLog(dict(log_path=str(tmp_path/'gateway.jsonl'),max_bytes=1024,backup_count=3))
    assert path.read_bytes()==before

def test_F07_aggregation_keeps_device_identity(tmp_path):
    now=[0.]
    log=EventLog(dict(log_path=str(tmp_path/'gateway.jsonl')),lambda:now[0])
    try:
        for device,count in [('node_01',3),('node_02',5)]:
            log.event(dict(device_id=device,message_id='individual-id',reason_code='RATE_LIMIT_EXCEEDED',count=count))
        now[0]=1;log.flush_pending()
        records=[json.loads(l) for l in (tmp_path/'gateway.jsonl').read_text().splitlines()]
        assert {r['device_id']:r['count'] for r in records}=={'node_01':3,'node_02':5}
        assert all(r['message_id'] is None for r in records)
    finally:log.close()
