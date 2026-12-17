import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest

import tomllib
from gateway.outbox import OutboxFull
from gateway.processing import Processor
from gateway.raw_envelope import Arrival, RAW_TOPIC, decode, encode
from gateway.raw_spool import RawSpool
from server.raw_consumer import Admission, Collision
from server.storage import Inbox, line_protocol
from server.validation import validate

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "docs/contracts/m04/fixtures"
INDEX = json.loads((FIXTURES/"index.json").read_text())
RUN = "m10-test"
CASES = [case for case in INDEX["fixtures"] if case["envelope"] == "source"]


@pytest.fixture
def models(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT/"Gateway")
    config = tomllib.loads(Path("config/common.toml").read_text())
    config["server_mqtt"]["ca_cert_path"] = None
    config["replay"]["sqlite_path"] = str(tmp_path/"m1.db")
    config["logging"]["log_path"] = str(tmp_path/"m1.jsonl")
    config["adaptive"]["enabled"] = False
    clock = SimpleNamespace(mono=0.0, wall=datetime.fromisoformat(INDEX["clock"]).timestamp())
    edge = Processor(config, None, clock=lambda: clock.mono, wall=lambda: clock.wall, auto_forward=False)
    raw = copy.deepcopy(config)
    raw["replay"]["sqlite_path"] = str(tmp_path/"m0.db")
    cloud = Admission(raw, RUN, clock=lambda: clock.mono, wall=lambda: clock.wall)
    try:
        yield edge, cloud, clock
    finally:
        edge.close()


def packet(topic, payload, qos=1, retain=False):
    arrival = Arrival(RUN, "gw_01", uuid4().hex, topic, qos, retain, False, 1,
                      uuid4().hex, uuid4().hex, 1, 1)
    return encode(arrival, payload)


def compare(models, topic, payload, qos=1, retain=False):
    edge, cloud, clock = models
    frame = packet(topic, payload, qos, retain)
    assert decode(frame, RUN, "gw_01")[1] == payload
    result = edge.process(topic, payload, qos, retain)
    _, other, mid, inserted, repeat = cloud.accept(frame)
    assert other == result
    assert not repeat
    if result == "ACCEPTED":
        row = edge.outbox.head()
        original = validate(row[3].encode())
        with cloud.open() as inbox:
            stored = inbox.db.execute("SELECT line FROM inbox WHERE message=?", (mid,)).fetchone()[0]
        assert inserted
        assert original["message_id"].lower() == mid
        # Processing clock output is intentionally model-local.
        normalize = lambda line: line.split(",processed_at=")[0] + " " + line.rsplit(" ",1)[1]
        assert normalize(stored) == normalize(line_protocol(original))
        edge.outbox.acknowledge(row, clock.wall)
    return result


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["path"])
def test_registry_occurrences(models, case):
    result = compare(models, case["topic"], (FIXTURES/case["path"]).read_bytes(),
                     case["qos"], case["retain"])
    if case["expected"]["target"] == "ACCEPTED":
        assert result == "ACCEPTED"


@pytest.mark.parametrize("payload,topic,qos,retain,reason", [
    (b"\xff", "node/node_01/data", 1, False, "INVALID_JSON"),
    (b"{", "node/node_01/data", 1, False, "INVALID_JSON"),
    (b'{"x": NaN}', "node/node_01/data", 1, False, "INVALID_JSON"),
    (b"{", "node/node_01/data", 0, False, "SOURCE_QOS_NOT_SUPPORTED"),
    (b"{", "node/node_01/data", 1, True, "RETAINED_PUBLICATION"),
    (b"{", "node/missing/data", 1, False, "UNKNOWN_DEVICE"),
    (b"{", "bad", 1, False, "INVALID_TOPIC"),
])
def test_order(models, payload, topic, qos, retain, reason):
    assert compare(models, topic, payload, qos, retain) == reason


def test_quota_independent_and_precedence(models):
    for _ in range(10):
        assert compare(models, "node/node_01/data", b"{") == "INVALID_JSON"
    assert compare(models, "node/node_01/data", b"{", 0, True) == "RATE_LIMIT_EXCEEDED"
    assert compare(models, "node/node_02/data", b"{") == "INVALID_JSON"
    models[2].mono += .2
    assert compare(models, "node/node_01/data", b"{") == "INVALID_JSON"


def test_raw_retransmit_collision_expiry_and_sink_duplicate(models):
    edge, cloud, clock = models
    data = json.loads((FIXTURES/"legacy-node01.json").read_bytes())
    topic = "node/node_01/data"
    frame = packet(topic, json.dumps(data).encode())
    first = cloud.accept(frame)
    assert first[1:] == ("ACCEPTED", data["message_id"].lower(), True, False)
    tokens = cloud.source.buckets["node_01"].tokens
    restarted = Admission(cloud.config, RUN, clock=lambda: clock.mono, wall=lambda: clock.wall)
    assert restarted.accept(frame)[1:] == (*first[1:-1], True)
    assert restarted.source.buckets["node_01"].tokens == 10
    assert cloud.accept(frame)[-1]
    assert cloud.source.buckets["node_01"].tokens == tokens
    arrival, _ = decode(frame, RUN, "gw_01")
    with pytest.raises(Collision):
        cloud.accept(encode(arrival,b"{"))
    data["message_id"] = data["message_id"].upper()
    assert cloud.accept(packet(topic, json.dumps(data).encode()))[1] == "REPLAY_DETECTED"
    clock.wall += 600
    clock.mono += 600
    data["timestamp"] = datetime.fromtimestamp(clock.wall, timezone.utc).isoformat().replace("+00:00","Z")
    assert cloud.accept(packet(topic, json.dumps(data).encode()))[1:] == (
        "ACCEPTED", data["message_id"].lower(), False, False)


@pytest.mark.parametrize("age,reason", [(-30,"ACCEPTED"),(-30.001,"TIMESTAMP_OUT_OF_WINDOW"),
                                        (120,"ACCEPTED"),(120.001,"TIMESTAMP_OUT_OF_WINDOW")])
def test_freshness_edges(models, age, reason):
    clock = models[2]
    data = json.loads((FIXTURES/"legacy-node01.json").read_bytes())
    data["timestamp"] = datetime.fromtimestamp(clock.wall-age,timezone.utc).isoformat().replace("+00:00","Z")
    assert compare(models,"node/node_01/data",json.dumps(data).encode()) == reason


def test_rollback_and_ledger_limit(models):
    _, cloud, _ = models
    raw = (FIXTURES/"legacy-node01.json").read_bytes()
    frame = packet("node/node_01/data",raw)
    with cloud.open() as inbox:
        inbox.db.execute("""CREATE TRIGGER reject_occurrence BEFORE INSERT ON raw_occurrence
                            BEGIN SELECT RAISE(ABORT,'fault'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        cloud.accept(frame)
    assert cloud.source.buckets["node_01"].tokens == 10
    with cloud.open() as inbox:
        assert inbox.db.execute("SELECT count(*) FROM raw_replay").fetchone()[0] == 0
        assert inbox.counts()["pending"] == 0
        inbox.db.execute("DROP TRIGGER reject_occurrence")
    assert cloud.accept(frame)[1] == "ACCEPTED"
    cloud.row_limit = 1
    with pytest.raises(OSError, match="capacity"):
        cloud.accept(packet("node/node_01/data",b"{"))
    assert cloud.accept(frame)[-1]


def test_raw_fifo_restart_and_limit(models, tmp_path):
    edge, _, _ = models
    cfg = dict(edge.c["outbox"], max_pending_messages=2)
    path = tmp_path/"spool.sqlite3"
    spool = RawSpool(path,cfg,64<<20)
    payloads = [b"\xff{",b"{"]
    for raw in payloads:
        frame = packet("node/node_01/data",raw)
        arrival, _ = decode(frame,RUN,"gw_01")
        spool.accept(arrival.occurrence,RAW_TOPIC,frame)
    with pytest.raises(OutboxFull):
        spool.accept(uuid4().hex,RAW_TOPIC,b"third")
    spool.failed(spool.head(),5.0)
    spool.close()
    spool = RawSpool(path,cfg,64<<20)
    try:
        assert spool.head()[5:] == (1,5.0)
        for raw in payloads:
            row=spool.head()
            assert decode(row[3], RUN, "gw_01")[1] == raw
            spool.acknowledge(row,0.0)
        assert spool.pending==0
    finally:
        spool.close()


def test_manual_ack_failure_and_server_restart(models):
    from threading import Event
    from unittest.mock import Mock
    from server.raw_consumer import RawConsumer

    _, cloud, clock = models
    frame = packet("node/node_01/data", (FIXTURES/"legacy-node01.json").read_bytes())
    message = SimpleNamespace(topic=RAW_TOPIC, qos=1, retain=False, mid=18, payload=frame)
    consumer=RawConsumer.__new__(RawConsumer)
    consumer.trace=None
    consumer.admission=cloud
    consumer.rejected=0
    consumer.stop=Event()
    consumer.storage_failed=Event()
    link=Mock()
    link.ack.side_effect=ConnectionError("after commit, before ACK")
    with pytest.raises(ConnectionError):
        consumer.on_message(link,None,message)
    with cloud.open() as inbox:
        assert inbox.counts()["pending"]==1
    consumer.admission=Admission(cloud.config,RUN,clock=lambda:clock.mono,wall=lambda:clock.wall)
    link.ack.side_effect=None
    consumer.on_message(link,None,message)
    assert link.ack.call_count==2
    assert consumer.admission.source.buckets["node_01"].tokens==10


def test_influx_retry_and_idempotent_write_projection(models, tmp_path, monkeypatch):
    from threading import Event
    from unittest.mock import Mock
    from urllib.error import HTTPError
    from server.consumer import Consumer

    _, cloud, _ = models
    cloud.accept(packet("node/node_01/data", (FIXTURES/"legacy-node01.json").read_bytes()))
    writes=[]
    writer=Mock()
    def write(line):
        writes.append(line)
        if len(writes)==1:
            raise HTTPError("http://test.local",503,"test",None,None)
    writer.write.side_effect=write
    monkeypatch.setattr("server.consumer.InfluxWriter",lambda *args:writer)
    monkeypatch.setattr("server.consumer.secret",lambda *_:"fixture")
    for name in ("INFLUX_URL","INFLUX_ORG","INFLUX_BUCKET","MQTT_HOST"):
        monkeypatch.setenv(name,"mock")
    delivered=Inbox.delivered
    def crash(*args):
        raise RuntimeError("crash after HTTP 204")
    monkeypatch.setattr(Inbox,"delivered",crash)
    def make():
        consumer=Consumer.__new__(Consumer)
        consumer.path=cloud.path
        consumer.health=tmp_path/"ready"
        consumer.ready=Event()
        consumer.stop=Event()
        consumer.storage_failed=Event()
        consumer.rejected=0
        consumer.mqtt=Mock()
        return consumer
    with pytest.raises(RuntimeError,match="after HTTP"):
        make().run()
    with cloud.open() as inbox:
        assert inbox.counts()["pending"]==1
    second=make()
    def complete(inbox, *args):
        delivered(inbox,*args)
        second.stop.set()
    monkeypatch.setattr(Inbox,"delivered",complete)
    second.run()
    assert len(writes)==3 and len(set(writes))==1
    with cloud.open() as inbox:
        assert inbox.counts()["delivered"]==1


def test_post_puback_cleanup_failure_reuses_frame(models, tmp_path, monkeypatch):
    from gateway.raw_forward import RawForward

    edge, _, _ = models
    config=copy.deepcopy(edge.c)
    config["replay"]["sqlite_path"]=str(tmp_path/"raw.sqlite3")
    seen=[]
    def send(topic, frame):
        seen.append(frame)
        return "FORWARDED_CONFIRMED"
    forward=SimpleNamespace(publish_stored=send,ready=lambda:True)
    raw=RawForward(config,forward)
    frame=packet("node/node_01/data",b"\xff{")
    arrival,payload=decode(frame,RUN,"gw_01")
    raw.process(arrival,payload,None)
    def fail(*_):
        raise OutboxFull("fault after broker confirmation")
    with monkeypatch.context() as m:
        m.setattr(raw.outbox,"acknowledge",fail)
        assert raw.drain()=="OUTBOX_STORAGE_PRESSURE"
    assert raw.outbox.pending==1
    raw.close()
    raw=RawForward(config,forward)
    try:
        assert raw.drain()=="FORWARDED_CONFIRMED"
        assert seen==[frame,frame]
        assert raw.outbox.pending==0
    finally:
        raw.close()


@pytest.mark.parametrize("limit",["max_pending_bytes","min_free_bytes","wal_max_bytes"])
def test_raw_storage_guards(models,tmp_path,limit):
    edge, _, _ = models
    overrides=dict(max_pending_bytes=1,min_free_bytes=10**15,wal_max_bytes=1)
    settings=dict(edge.c["outbox"],**{limit:overrides[limit]})
    spool=RawSpool(tmp_path/"limits.db",settings,64<<20)
    try:
        with pytest.raises(OutboxFull):
            spool.accept(uuid4().hex,RAW_TOPIC,b"frame")
        assert spool.pending==0
    finally:
        spool.close()


def test_static_trace_binding_is_durable_until_forward_cleanup(models):
    edge, _, clock = models
    edge.outbox.enable_occurrence_trace()
    occurrence=uuid4().hex
    assert edge.process("node/node_01/data",(FIXTURES/"legacy-node01.json").read_bytes(),
                        occurrence=occurrence)=="ACCEPTED"
    with sqlite3.connect(edge.outbox.path) as reader:
        assert reader.execute("select occurrence from m10_outbox_trace").fetchone()==(occurrence,)
    edge.outbox.acknowledge(edge.outbox.head(),clock.wall)
    assert edge.outbox.db.execute("select count(*) from m10_outbox_trace").fetchone()[0]==0
