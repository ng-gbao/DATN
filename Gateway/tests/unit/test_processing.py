import json
import random
import time
from datetime import datetime,timezone,timedelta
import pytest
from gateway.processing import Bucket,Processor
from scripts.node import payload

def test_AT17_fake_clock():
    now=[0.]
    b=Bucket(5,10,lambda:now[0])
    assert sum(b.take() for _ in range(20))==10
    now[0]=.2
    assert b.take()
    assert not b.take()

@pytest.mark.parametrize("topic,expected", [("bad","INVALID_TOPIC"),("node/unknown/data","UNKNOWN_DEVICE")])
def test_AT08_topic(processor,topic,expected):
    p,out=processor
    assert p.process(topic,b"{")==expected
    assert not out

@pytest.mark.parametrize("patch", [
    {"message_id":"00000000-0000-1000-8000-000000000000"},
    {"timestamp":"2026-11-10T00:00:00+00:00"}, {"measurements":{"temperature_c":True}},
    {"measurements":{"temperature_c":"20"}},{"measurements":{"temperature_c":None}},
    {"measurements":{}},{"measurements":{"unknown":1}}, {"extra":1},
    {"measurements":{"temperature_c":86}}, {"message_id":None}
])
def test_AT10_schema(processor,patch):
    p,out=processor
    data=json.loads(payload()); data.update(patch)
    assert p.process("node/node_01/data",json.dumps(data).encode())=="SCHEMA_INVALID"
    assert not out

@pytest.mark.parametrize("raw",[b'{"a":NaN}',b'{"a":Infinity}',b'{"a":1,"a":2}',b'\xff'])
def test_AT09_strict_json(processor,raw):
    assert processor[0].process("node/node_01/data",raw)=="INVALID_JSON"

def test_AT16_persistent_replay(config):
    raw=payload()
    p=Processor(config,lambda d:"FORWARDED_CONFIRMED")
    assert p.process("node/node_01/data",raw)=="FORWARDED_CONFIRMED"
    p.close()
    p=Processor(config,lambda d:pytest.fail("Replay forwarded"))
    assert p.process("node/node_01/data",raw)=="REPLAY_DETECTED"
    p.close()

def test_replay_expiry(config):
    now=[time.time()]
    p=Processor(config,lambda d:"FORWARDED_CONFIRMED",wall=lambda:now[0])
    raw=json.loads(payload())
    assert p.process("node/node_01/data",json.dumps(raw).encode())=="FORWARDED_CONFIRMED"
    now[0]+=601
    raw["timestamp"]=datetime.fromtimestamp(now[0],timezone.utc).isoformat().replace("+00:00","Z")
    assert p.process("node/node_01/data",json.dumps(raw).encode())=="FORWARDED_CONFIRMED"
    p.close()

def test_AT18_independent_quota(config):
    # Quota isolation is a zero-elapsed burst. Disk/CPU scheduling must not
    # refill the bucket while the test constructs eleven durable messages.
    p=Processor(config,lambda data:"FORWARDED_CONFIRMED",clock=lambda:0.)
    rng=random.Random(20)
    try:
        reasons=[p.process("node/node_01/data",payload(rng=rng)) for _ in range(11)]
        assert reasons.count("FORWARDED_CONFIRMED")==10
        assert reasons[-1]=="RATE_LIMIT_EXCEEDED"
        assert p.process("node/node_02/data",payload("node_02",rng))=="FORWARDED_CONFIRMED"
    finally:
        p.close()

def test_forward_failure_accounting(config):
    p=Processor(config,lambda d:"FORWARD_TIMEOUT")
    raw=payload()
    assert p.process("node/node_01/data",raw)=="FORWARD_TIMEOUT"
    assert p.summary()["accepted"]==1
    assert p.summary()["forward_failed"]==1
    assert p.summary()["forwarded_confirmed"]==0
    assert not p.summary()["rejected_by_reason"]
    assert p.process("node/node_01/data",raw)=="REPLAY_DETECTED"
    p.close()

@pytest.mark.parametrize("key",["device_id","message_id","timestamp","measurements"])
def test_AT10_missing_field(processor,key):
    data=json.loads(payload());del data[key]
    assert processor[0].process("node/node_01/data",json.dumps(data).encode())=="SCHEMA_INVALID"
