import json
import random
import socket
import ssl
import subprocess
import time
from pathlib import Path
import pytest
from gateway.mqtt import Connection
from scripts.node import payload
from tests.conftest import wait_for

@pytest.mark.parametrize("device",["node_01","node_02"],ids=["AT01","AT02"])
def test_valid(harness,device):
    h=harness
    raw=payload(device)
    source=json.loads(raw)
    h.send(device,raw)
    wait_for(lambda:len(h.received)==1)
    time.sleep(.2)
    assert len(h.received)==1
    actual=h.received[0]
    assert {k:actual[k] for k in source}==source
    assert actual["gateway_id"]=="gw_01"
    assert actual["processed_at"].endswith("Z")
    wait_for(lambda:h.summary().get("forwarded_confirmed")==1)

@pytest.mark.parametrize("user,password",[(None,None),("node_01","wrong"),("unknown","wrong")],ids=["AT03","AT04","AT08"])
def test_auth(harness,user,password):
    h=harness
    c=Connection("127.0.0.1",h.config["local_mqtt"]["port"],user,password)
    try:
        assert not c.start(.6)
        assert c.reason is not None and c.reason.is_failure
        assert c.publish("node/node_01/data",payload())=="FORWARD_FAILED"
        assert not h.received
        assert not h.events()
    finally:c.close()

def test_AT05_publish_acl(harness):
    h=harness
    h.send("node_01",payload("node_02"),"node/node_02/data")
    time.sleep(.3)
    assert not h.events()
    assert not h.received
    logs=h.brokers.logs("local")
    assert "Denied PUBLISH" in logs

def test_AT06_subscribe_acl(harness):
    h=harness
    spy=[]
    c=h.client("node_01",topic="node/+/data",handler=lambda m:spy.append(m.payload))
    h.send("node_02",payload("node_02"))
    wait_for(lambda:len(h.received)==1)
    time.sleep(.2)
    assert not spy

@pytest.mark.parametrize("scenario,reason",[
    ("mismatch","DEVICE_ID_MISMATCH"),("malformed","INVALID_JSON"),
    ("range","SCHEMA_INVALID"),("sensor","SENSOR_FIELDS_NOT_ALLOWED"),
    ("oversize","PAYLOAD_TOO_LARGE"),("stale","TIMESTAMP_OUT_OF_WINDOW"),
    ("future","TIMESTAMP_OUT_OF_WINDOW")],ids=["AT07","AT09","AT10","AT11","AT12","AT13","AT14"])
def test_rejected(harness,scenario,reason):
    h=harness
    device = "node_02" if scenario == "sensor" else "node_01"
    h.send(device,payload(device,scenario=scenario))
    wait_for(lambda:bool(h.events()))
    assert h.events()[-1]["reason_code"]==reason
    wait_for(lambda:h.summary().get("rejected_by_reason")=={reason:1})
    assert h.summary()["rejected_by_reason"]=={reason:1}
    assert not h.received

def test_AT15_AT16_replay_restart(harness):
    h=harness
    raw=payload()
    h.send("node_01",raw)
    wait_for(lambda:len(h.received)==1)
    h.send("node_01",raw)
    wait_for(lambda:any(e["reason_code"]=="REPLAY_DETECTED" for e in h.events()))
    h.stop()
    h.start()
    h.send("node_01",raw)
    wait_for(lambda:sum(e["reason_code"]=="REPLAY_DETECTED" for e in h.events())==2)
    assert len(h.received)==1
    wait_for(lambda:h.summary().get("forwarded_confirmed")==0 and h.summary().get("rejected_by_reason")=={"REPLAY_DETECTED":1})
    assert h.summary()["forwarded_confirmed"]==0

def test_AT17_AT18_burst(harness):
    h=harness
    rng=random.Random(19)
    node=h.client("node_01")
    for _ in range(30):
        assert node.publish("node/node_01/data",payload(rng=rng))=="FORWARDED_CONFIRMED"
    h.send("node_02",payload("node_02",rng))
    wait_for(lambda:h.summary().get("received")==31)
    counts=h.summary()
    assert counts["rejected_by_reason"]["RATE_LIMIT_EXCEEDED"]>0
    assert 10<=counts["accepted"]<31
    wait_for(lambda:h.summary().get("outbox",{}).get("pending")==0)
    wait_for(lambda:any(m["device_id"]=="node_02" for m in h.received))

def test_AT19_AT20_tls(config,brokers):
    port=config["server_mqtt"]["port"]
    c=Connection("127.0.0.1",port,ca=".local/runtime/wrong-ca.crt")
    try:
        assert not c.start(.5)
        assert not c.ready.is_set()
    finally: c.close()
    good=ssl.create_default_context(cafile=".local/runtime/mock-ca.crt")
    with socket.create_connection(("127.0.0.1",port)) as s:
        with good.wrap_socket(s,server_hostname="localhost") as tls:
            assert tls.version() in ("TLSv1.2","TLSv1.3")
    for ca,host in [(".local/runtime/wrong-ca.crt","localhost"),(".local/runtime/mock-ca.crt","wrong.invalid")]:
        ctx=ssl.create_default_context(cafile=ca)
        with socket.create_connection(("127.0.0.1",port)) as s:
            with pytest.raises(ssl.SSLCertVerificationError):
                ctx.wrap_socket(s,server_hostname=host)

def test_server_acl(harness):
    h=harness
    spy=[]
    h.client("gateway_server",True,"gateway/forward",lambda m:spy.append(m.payload))
    writer=h.client("receiver",True)
    writer.publish("gateway/forward",b'{"unauthorized":true}')
    time.sleep(.2)
    assert not h.received
    h.send("node_01",payload())
    wait_for(lambda:len(h.received)==1)
    assert not spy

def test_AT21_outage_recovery(harness):
    # Isolate only this Gateway stream. The mock broker and observer stay up,
    # avoiding a clean-session observer's reconnect/subscription race.
    from scripts.outbox_test_support import Relay
    h=harness
    h.stop()
    relay=Relay(target_port=h.config["server_mqtt"]["port"])
    h.file.write_text(h.file.read_text().replace('port='+str(h.config['server_mqtt']['port']), 'port='+str(relay.port)))
    try:
        h.start()
        wait_for(lambda:h.summary().get('health',{}).get('status')=='ready')
        relay.offline()
        wait_for(lambda:h.summary().get('health',{}).get('status')=='degraded')
        h.send('node_01',payload())
        wait_for(lambda:h.summary().get('outbox',{}).get('pending')==1)
        assert h.summary()['accepted']==1
        assert h.summary()['forwarded_confirmed']==0
        assert not h.received and h.proc.poll() is None
        relay.enabled=True
        wait_for(lambda:h.summary().get('forwarded_confirmed')==1,20)
        wait_for(lambda:len(h.received)==1)
        assert h.summary()['outbox']['pending']==0
        h.send('node_02',payload('node_02'))
        wait_for(lambda:h.summary().get('forwarded_confirmed')==2,20)
        wait_for(lambda:len(h.received)==2)
    finally:
        relay.close()

def test_AT23_seed(harness):
    h=harness
    scenarios=["normal","malformed","range","stale","future","sensor","mismatch","oversize"]
    expected=["FORWARDED_CONFIRMED","INVALID_JSON","SCHEMA_INVALID","TIMESTAMP_OUT_OF_WINDOW",
              "TIMESTAMP_OUT_OF_WINDOW","SENSOR_FIELDS_NOT_ALLOWED","DEVICE_ID_MISMATCH","PAYLOAD_TOO_LARGE"]
    rng=random.Random(42)
    records=[]
    for scenario,reason in zip(scenarios,expected):
        device = "node_02" if scenario == "sensor" else "node_01"
        h.send(device,payload(device,rng=rng,scenario=scenario))
        wait_for(lambda:len([e for e in h.events() if e["reason_code"]!="ACCEPTED"])==len(records)+1)
        actual=h.events()[-1]["reason_code"]
        records.append(dict(scenario=scenario,expected=reason,actual=actual))
        assert actual==reason
        time.sleep(.21)
    wait_for(lambda:h.summary().get("received")==8)
    summary=h.summary()
    assert summary["received"]==8 and summary["accepted"]==1 and summary["forwarded_confirmed"]==1
    assert sum(summary["rejected_by_reason"].values())==7
    Path(".local/reports/seed-run.json").write_text(json.dumps(dict(seed=42,records=records,counters=summary),indent=2))

@pytest.mark.systemd
def test_AT22_systemd():
    # Integration processors have separate paths; this test uses the installed VM service.
    try:
        subprocess.run(["systemctl","--user","start","simugw-processing"],check=True)
        time.sleep(.7)
        old=subprocess.check_output(["systemctl","--user","show","simugw-processing","-p","MainPID","--value"],text=True).strip()
        subprocess.run(["systemctl","--user","restart","simugw-processing"],check=True)
        time.sleep(.7)
        new=subprocess.check_output(["systemctl","--user","show","simugw-processing","-p","MainPID","--value"],text=True).strip()
        assert old!=new and new!="0"
        assert subprocess.check_output(["systemctl","--user","is-active","simugw-processing"],text=True).strip()=="active"
        logs=subprocess.check_output(["journalctl","--user","-u","simugw-processing","--no-pager"],text=True)
        assert '"outcome": "started"' in logs
    finally:
        subprocess.run(["systemctl","--user","stop","simugw-processing"],check=True)
