"""Durable acceptance, bounded resources, crash windows and MQTT ambiguity."""
import json
import os
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import paho.mqtt.client as mqtt
from gateway.config import load
from gateway.mqtt import Forwarder
from gateway.outbox import Outbox, OutboxFull
from gateway.processing import Processor
from scripts.node import payload


def queued(config, **kwargs):
    return Processor(config, lambda d: 'FORWARDED_CONFIRMED', auto_forward=False, **kwargs)


def send(p, device='node_01', data=None):
    return p.process(f'node/{device}/data', payload(device) if data is None else json.dumps(data).encode())


def test_additive_migration_preserves_legacy_case_and_values(config):
    path = config['replay']['sqlite_path']
    data = json.loads(payload())
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE replay (device TEXT,id TEXT,expires REAL,PRIMARY KEY(device,id))')
        db.execute('INSERT INTO replay VALUES(?,?,?)', ('node_01',data['message_id'].upper(),time.time()+600))
        before = db.execute('SELECT * FROM replay').fetchall()
    p = queued(config)
    try:
        assert p.replay.db.execute('SELECT * FROM replay').fetchall() == before
        assert send(p, data=data) == 'REPLAY_DETECTED'
        assert p.outbox.pending == 0
        assert p.replay.db.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        assert p.replay.db.execute('PRAGMA synchronous').fetchone() == (2,)
    finally:
        p.close()


def test_replay_and_payload_insert_roll_back_together(config):
    p = queued(config)
    data = json.loads(payload())
    p.outbox.db.execute("CREATE TRIGGER injected BEFORE INSERT ON outbox BEGIN SELECT RAISE(ABORT,'injected'); END")
    try:
        with pytest.raises(sqlite3.IntegrityError): send(p, data=data)
        assert p.outbox.db.execute('SELECT count(*) FROM replay').fetchone() == (0,)
        assert p.outbox.db.execute('SELECT count(*) FROM outbox').fetchone() == (0,)
        p.outbox.db.execute('DROP TRIGGER injected')
        assert send(p, data=data) == 'ACCEPTED'
    finally:
        p.close()


@pytest.mark.parametrize('bound', ['count','bytes'])
def test_capacity_refusal_has_no_claim_and_recovers(config, bound):
    if bound == 'count': config['outbox']['max_pending_messages'] = 1
    else: config['outbox']['max_pending_bytes'] = 400
    p = queued(config)
    first, second = json.loads(payload()), json.loads(payload())
    second['message_id'] = str(uuid.uuid4())
    try:
        assert send(p,data=first) == 'ACCEPTED'
        assert send(p,data=second) == 'OUTBOX_FULL'
        assert p.outbox.pending == 1
        assert p.outbox.db.execute('SELECT count(*) FROM replay WHERE id=?',(second['message_id'],)).fetchone() == (0,)
        assert p.drain(paced=False) == 'FORWARDED_CONFIRMED'
        assert send(p,data=second) == 'ACCEPTED'
        assert p.summary()['rejected_by_reason'] == {'OUTBOX_FULL':1}
    finally:
        p.close()


def test_database_page_boundary_rolls_back_claim(config):
    p = queued(config)
    try:
        db = p.outbox.db
        db.execute(f"PRAGMA max_page_count={db.execute('PRAGMA page_count').fetchone()[0]}")
        # A large gateway ID exercises the actual SQLite page boundary without
        # filling the VM disk. This is internal metadata, not a node schema change.
        p.c['gateway']['id'] = 'x'*65536
        data = json.loads(payload())
        assert send(p,data=data) == 'OUTBOX_FULL'
        assert db.execute('SELECT count(*) FROM replay').fetchone() == (0,)
        assert p.outbox.pending == 0
        p.c['gateway']['id'] = 'gw_01'
        assert send(p,data=data) == 'ACCEPTED'
    finally:
        p.close()


def test_disk_reserve_refuses_without_growth(config, monkeypatch):
    import gateway.outbox as module
    p = queued(config)
    monkeypatch.setattr(module.shutil,'disk_usage',lambda path:SimpleNamespace(free=0))
    try:
        size = p.outbox.summary()
        for _ in range(9): assert send(p) == 'OUTBOX_FULL'
        assert p.outbox.pending == 0
        assert p.outbox.summary() == size
    finally:
        p.close()


def test_pending_survives_ttl_case_replay_and_delayed_cleanup(config):
    now = [time.time()]
    p = queued(config, wall=lambda:now[0])
    data = json.loads(payload())
    assert send(p,data=data) == 'ACCEPTED'
    original = p.outbox.head()[3]
    p.close()
    now[0] += 700
    p = queued(config,wall=lambda:now[0])
    try:
        data['message_id'] = data['message_id'].upper()
        from datetime import datetime,timezone
        data['timestamp'] = datetime.fromtimestamp(now[0],timezone.utc).isoformat().replace('+00:00','Z')
        assert send(p,data=data) == 'REPLAY_DETECTED'
        assert p.outbox.head()[3] == original
        assert p.drain(paced=False) == 'FORWARDED_CONFIRMED'
        assert send(p,data=data) == 'REPLAY_DETECTED'
    finally:
        p.close()


def test_paced_fifo_and_bounded_exponential_retry(config):
    now=[time.time()]; calls=[]
    p=Processor(config,lambda d:calls.append(d) or 'FORWARD_TIMEOUT',clock=lambda:now[0],wall=lambda:now[0],auto_forward=False)
    try:
        assert send(p) == send(p,'node_02') == 'ACCEPTED'
        for delay in [1,2,4,8,16,16]:
            before=len(calls)
            assert p.drain() == 'FORWARD_TIMEOUT'
            assert p.retry_at == now[0]+delay
            for _ in range(100): assert p.drain() is None
            assert len(calls) == before+1
            now[0] += delay
        assert p.outbox.pending == 2
        assert p.counts['retry_attempts'] == 5
        delivered=[];p.forward=lambda d:delivered.append(d) or 'FORWARDED_CONFIRMED'
        assert p.drain() == 'FORWARDED_CONFIRMED'
        assert p.outbox.pending == 1
        assert p.drain() is None
        now[0] += .101
        assert p.drain() == 'FORWARDED_CONFIRMED'
        assert p.outbox.pending == 0
        assert [d['device_id'] for d in delivered] == ['node_01','node_02']
        assert len({json.dumps(d,sort_keys=True) for d in calls}) == 1
    finally:p.close()


def test_reconnect_bypasses_backoff(config):
    ready=[True]; reasons=['FORWARD_TIMEOUT','FORWARDED_CONFIRMED']
    class Sender:
        def ready(self):return ready[0]
        def __call__(self,d):return reasons.pop(0)
    p=Processor(config,Sender(),auto_forward=False)
    try:
        assert send(p)=='ACCEPTED'
        assert p.drain()=='FORWARD_TIMEOUT'
        ready[0]=False; assert p.drain() is None
        ready[0]=True; assert p.drain(paced=False)=='FORWARDED_CONFIRMED'
    finally:p.close()


@pytest.mark.parametrize('rc',[mqtt.MQTT_ERR_SUCCESS,mqtt.MQTT_ERR_NO_CONN])
def test_uncertain_paho_object_reused_and_late_puback(config,rc):
    calls=[]; published=[False]
    info=SimpleNamespace(rc=rc,is_published=lambda:published[0])
    connection=SimpleNamespace(ready=SimpleNamespace(is_set=lambda:True),
        client=SimpleNamespace(publish=lambda *a,**k:calls.append((a,k)) or info),
        confirm=lambda *a:'FORWARD_TIMEOUT')
    sender=Forwarder.__new__(Forwarder);sender.c=config['server_mqtt'];sender.connection=connection;sender.active=None
    for _ in range(50):assert sender.publish_stored('gateway/forward','exact bytes')=='FORWARD_TIMEOUT'
    assert len(calls)==1
    assert calls[0][1]=={'qos':1,'retain':False}
    published[0]=True
    assert sender.publish_stored('gateway/forward','exact bytes')=='FORWARDED_CONFIRMED'
    assert sender.active is None
    assert len(calls)==1


def test_no_two_live_owners(config):
    p=queued(config)
    try:
        with pytest.raises(RuntimeError,match='active owner'):queued(config)
    finally:p.close()


@pytest.mark.parametrize('stage',['before_commit','after_commit','after_puback'])
def test_sigkill_transaction_and_ack_windows(config,tmp_path,stage):
    cfg=tmp_path/'config.json';cfg.write_text(json.dumps(config))
    marker=tmp_path/'barrier';source=tmp_path/'source.json';source.write_bytes(payload())
    # A marker is emitted at the precise requested failure window; the parent
    # then SIGKILLs only this controlled child, never the VM or real database.
    code='''
import json,sys,time
from pathlib import Path
from gateway.processing import Processor
cfg,marker,source,stage=map(str,sys.argv[1:])
c=json.loads(Path(cfg).read_text())
def barrier(*args):
    Path(marker).write_text('ready')
    time.sleep(60)
p=Processor(c,lambda d:'FORWARDED_CONFIRMED',auto_forward=False)
if stage=='before_commit':
    p.outbox.db.create_function('barrier',0,barrier)
    p.outbox.db.execute("CREATE TRIGGER pause BEFORE INSERT ON outbox BEGIN SELECT barrier(); END")
if stage=='after_puback':p.outbox.acknowledge=barrier
p.process('node/node_01/data',Path(source).read_bytes())
if stage=='after_puback':p.drain(paced=False)
barrier()
'''
    child=subprocess.Popen([sys.executable,'-c',code,str(cfg),str(marker),str(source),stage],env=dict(os.environ,PYTHONPATH='src'))
    try:
        deadline=time.monotonic()+8
        while not marker.exists() and time.monotonic()<deadline:
            assert child.poll() is None
            time.sleep(.01)
        assert marker.exists()
    finally:
        child.kill();child.wait(5)
    p=queued(config)
    try:
        assert p.outbox.db.execute('PRAGMA integrity_check').fetchone()==('ok',)
        if stage=='before_commit':
            assert p.outbox.pending==0
            assert p.outbox.db.execute('SELECT count(*) FROM replay').fetchone()==(0,)
            p.outbox.db.execute('DROP TRIGGER pause')
            assert p.process('node/node_01/data',source.read_bytes())=='ACCEPTED'
        else:
            assert p.outbox.pending==1
            assert p.process('node/node_01/data',source.read_bytes())=='REPLAY_DETECTED'
        assert p.drain(paced=False)=='FORWARDED_CONFIRMED'
        assert p.outbox.pending==0
    finally:p.close()


def test_wal_pinned_reader_backpressure_is_bounded(config):
    config['outbox']['wal_max_bytes']=2097152
    p=queued(config)
    reader=sqlite3.connect(config['replay']['sqlite_path'])
    try:
        p.outbox.db.execute('PRAGMA wal_autocheckpoint=0')
        reader.execute('BEGIN');reader.execute('SELECT * FROM outbox').fetchall()
        # Exercise bounded writes without relying on rate limiting or large input.
        rowdata=json.loads(payload())
        assert send(p,data=rowdata)=='ACCEPTED'
        row=p.outbox.head()
        for i in range(400):
            try:p.outbox.failed(row,float(i))
            except OutboxFull:break
        else:pytest.fail('Pinned reader did not trigger backpressure')
        assert p.outbox.summary()['wal_bytes'] < config['outbox']['wal_max_bytes']
        before=p.outbox.summary()['wal_bytes']
        with pytest.raises(OutboxFull):p.outbox.failed(row,999)
        assert p.outbox.summary()['wal_bytes']==before
        reader.rollback()
        p.outbox.failed(row,999)
        assert p.outbox.pending==1
    finally:reader.close();p.close()


@pytest.mark.parametrize('key,value', [('max_pending_messages',0),('batch_size',True),('retry_initial_seconds',float('inf')),
    ('retry_max_seconds',0.1),('max_per_second',0),('poll_interval_seconds',0),('wal_max_bytes',1)])
def test_invalid_outbox_config(tmp_path,key,value):
    f=tmp_path/'bad.toml';encoded='true' if value is True else ('inf' if value==float('inf') else str(value))
    f.write_text(f'[outbox]\n{key}={encoded}\n')
    with pytest.raises(ValueError):load(f)
