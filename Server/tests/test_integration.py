"""Run with RUN_INTEGRATION=1 after provisioning and compose up --wait.

Uses the local development stack and restarts its services; no external systems.
"""

import base64
import csv
import io
import json
import os
import socket
import ssl
import subprocess
import threading
import time
import uuid
from pathlib import Path

import pytest

from scripts.mock_gateway import telemetry
from server.mqtt import TOPIC, client

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("RUN_INTEGRATION") != "1",
        reason="set RUN_INTEGRATION=1 for live Docker tests",
    ),
]
ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
PORT = int(os.environ.get("MQTT_PORT", "8883"))


def gateway_value(value):
    assert value.startswith("b64:")
    return base64.urlsafe_b64decode(value[4:]).decode("utf-8", "surrogatepass")


def compose(*args):
    return subprocess.run(
        ["docker", "compose", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def wait_for(check, timeout=40):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(0.2)
    raise AssertionError("condition did not become true before timeout")


class Peer:
    def __init__(self, role="gateway", password=None):
        self.ident = "test-" + uuid.uuid4().hex
        password = (
            password
            if password is not None
            else (ROOT / "secrets" / f"{role}_password").read_text().strip()
        )
        self.connection = client(
            self.ident, role, password, str(ROOT / "secrets/ca.crt")
        )
        self.connected = threading.Event()
        self.subscribed = threading.Event()
        self.messages = []
        self.reason = None

        def connected(c, u, flags, reason, properties):
            self.reason = reason
            self.connected.set()

        self.connection.on_connect = connected
        self.connection.on_message = lambda c, u, msg: self.messages.append(msg.payload)
        self.connection.on_subscribe = lambda *args: self.subscribed.set()
        self.connection.connect(HOST, PORT, 20)
        self.connection.loop_start()
        assert self.connected.wait(10)

    def subscribe(self):
        self.connection.subscribe(TOPIC, qos=1)
        assert self.subscribed.wait(10)

    def publish(self, payload, topic=TOPIC):
        info = self.connection.publish(topic, payload, qos=1, retain=False)
        info.wait_for_publish(10)
        assert info.is_published()

    def close(self):
        self.connection.disconnect()
        self.connection.loop_stop()


@pytest.fixture
def gateway():
    peer = Peer()
    assert not peer.reason.is_failure
    yield peer
    peer.close()


def query(ids):
    expression = " or ".join(
        f"r.message_id == {json.dumps(mid.lower())}" for mid in ids
    )
    flux = f'from(bucket: "{os.environ.get("INFLUX_BUCKET", "telemetry")}") |> range(start: 0) |> filter(fn: (r) => r._measurement == "telemetry" and ({expression}))'
    raw = compose(
        "exec",
        "-T",
        "influxdb",
        "sh",
        "-c",
        'exec influx query --raw --org "$DOCKER_INFLUXDB_INIT_ORG" --token "$(cat /run/secrets/influx_token)" "$1"',
        "sh",
        flux,
    )
    rows = []
    header = None
    datatypes = None
    for row in csv.reader(io.StringIO(raw)):
        if row and row[0] == "#datatype":
            datatypes = row
        if not row or row[0].startswith("#"):
            continue
        if "_field" in row:
            header = row
        elif header:
            value = dict(zip(header, row))
            value["_value_datatype"] = datatypes[header.index("_value")]
            rows.append(value)
    return rows


def stored(ids, count):
    def check():
        try:
            rows = query(ids)
            return rows if len(rows) == count else None
        except subprocess.CalledProcessError:
            return None  # Influx may still be starting after the outage test.

    return wait_for(check)


def test_valid_two_devices_same_timestamp_and_correct_fields(gateway):
    first = telemetry("node_01")
    second = telemetry("node_01", first["timestamp"])
    third = telemetry("node_02", first["timestamp"])
    for obj in (first, second, third):
        gateway.publish(json.dumps(obj))
    rows = stored([o["message_id"] for o in (first, second, third)], 18)
    assert len({r["message_id"] for r in rows}) == 3
    for obj in (first, second, third):
        own = {r["_field"]: r for r in rows if r["message_id"] == obj["message_id"]}
        for key, value in obj["measurements"].items():
            assert float(own[key]["_value"]) == value
        assert own["processed_at"]["_value"] == obj["processed_at"]
        assert own["source_timestamp"]["_value"] == obj["timestamp"]
        assert own["source_message_id"]["_value"] == obj["message_id"]
        assert gateway_value(own["processed_at"]["gateway_id"]) == obj["gateway_id"]
        from datetime import datetime

        assert datetime.fromisoformat(
            own["processed_at"]["_time"]
        ) == datetime.fromisoformat(obj["timestamp"])


def test_invalid_rejection_and_consumer_survival(gateway):
    bad = telemetry("node_01")
    bad["extra"] = 1
    bad2 = telemetry("node_02")
    bad2["measurements"] = {"aqi": True}
    for raw in (
        "{broken",
        json.dumps(bad),
        json.dumps(bad2),
        '{"a":1,"a":2}',
        '{"a":NaN}',
    ):
        gateway.publish(raw)
    good = telemetry("node_01")
    gateway.publish(json.dumps(good))
    stored([good["message_id"]], 6)
    assert query([bad["message_id"], bad2["message_id"]]) == []
    assert "REJECTED" in compose("logs", "--no-color", "consumer")


def test_duplicates_case_insensitive_after_restart(gateway):
    obj = telemetry("node_01")
    gateway.publish(json.dumps(obj))
    stored([obj["message_id"]], 6)
    duplicate = {
        **obj,
        "message_id": obj["message_id"].upper(),
        "measurements": {"temperature_c": 80},
    }
    gateway.publish(json.dumps(duplicate))
    compose("restart", "consumer")
    wait_for(lambda: "healthy" in compose("ps", "--format", "{{.Health}}", "consumer"))
    gateway.publish(json.dumps(duplicate))
    time.sleep(1)
    rows = query([obj["message_id"]])
    assert len(rows) == 6
    assert next(r["_value"] for r in rows if r["_field"] == "temperature_c") == "26.4"
    assert "DUPLICATE" in compose("logs", "--no-color", "consumer")


def test_authentication_acl_and_broker_puback_is_not_storage(gateway):
    refused = Peer(password="invalid-development-password")
    try:
        assert refused.reason.is_failure
    finally:
        refused.close()
    anonymous = client(
        "anonymous-" + uuid.uuid4().hex, None, None, str(ROOT / "secrets/ca.crt")
    )
    rejected = threading.Event()
    anonymous.on_connect = (
        lambda c, u, f, reason, p: rejected.set() if reason.is_failure else None
    )
    anonymous.connect(HOST, PORT)
    anonymous.loop_start()
    try:
        assert rejected.wait(10)
    finally:
        anonymous.disconnect()
        anonymous.loop_stop()
    observer = Peer("consumer")
    try:
        observer.subscribe()
        gateway.subscribe()  # Mosquitto may grant SUBACK but filters all deliveries.
        denied = telemetry("node_01")
        observer.publish(
            json.dumps(denied)
        )  # MQTT 3.1.1 may PUBACK unauthorized publishes.
        gateway.publish(json.dumps(denied), "gateway/forbidden")
        good = telemetry("node_01")
        gateway.publish(json.dumps(good))
        wait_for(lambda: bool(observer.messages))
        time.sleep(0.5)
        assert len(observer.messages) == 1
        assert not gateway.messages
        assert query([denied["message_id"]]) == []
    finally:
        observer.close()


def test_tls_validation_and_plaintext_refusal():
    for context, name in (
        (ssl.create_default_context(), "localhost"),
        (
            ssl.create_default_context(cafile=str(ROOT / "secrets/ca.crt")),
            "wrong.invalid",
        ),
    ):
        with socket.create_connection((HOST, PORT), timeout=5) as sock:
            with pytest.raises(ssl.SSLCertVerificationError):
                context.wrap_socket(sock, server_hostname=name)
    with socket.create_connection((HOST, PORT), timeout=5) as sock:
        sock.settimeout(5)
        sock.sendall(b"\x10\x0c\x00\x04MQTT\x04\x02\x00\x3c\x00\x00")
        try:
            assert sock.recv(4) == b""
        except ConnectionResetError:
            pass


def test_broker_reconnect_resubscribe():
    before = compose("logs", "--no-color", "consumer").count("READY:")
    compose("restart", "mosquitto")
    wait_for(lambda: compose("logs", "--no-color", "consumer").count("READY:") > before)
    gateway = Peer()
    try:
        obj = telemetry("node_02")
        gateway.publish(json.dumps(obj))
        stored([obj["message_id"]], 6)
    finally:
        gateway.close()


def test_durable_retry_across_database_outage_and_consumer_restart(gateway):
    obj = telemetry("node_02")
    compose("stop", "influxdb")
    try:
        gateway.publish(json.dumps(obj))
        sql = "import sqlite3,sys; c=sqlite3.connect('/state/inbox.sqlite3'); sys.exit(0 if c.execute('SELECT count(*) FROM inbox WHERE device=? AND message=? AND delivered=0', ('node_02',sys.argv[1])).fetchone()[0] == 1 else 1)"

        def pending():
            try:
                compose(
                    "exec", "-T", "consumer", "python", "-c", sql, obj["message_id"]
                )
                return True
            except subprocess.CalledProcessError:
                return False

        wait_for(pending)
        compose("restart", "consumer")
    finally:
        compose("start", "influxdb")
    stored([obj["message_id"]], 6)


def test_replay_after_database_commit_before_local_mark(gateway):
    obj = telemetry("node_01")
    gateway.publish(json.dumps(obj))
    stored([obj["message_id"]], 6)
    # Recreate the exact crash window: Influx committed, local delivered mark lost.
    sql = "import sqlite3,sys; c=sqlite3.connect('/state/inbox.sqlite3'); c.execute('UPDATE inbox SET delivered=0 WHERE device=? AND message=?', ('node_01',sys.argv[1])); c.commit()"
    compose("exec", "-T", "consumer", "python", "-c", sql, obj["message_id"])
    compose("restart", "consumer")
    wait_for(lambda: "healthy" in compose("ps", "--format", "{{.Health}}", "consumer"))
    assert len(query([obj["message_id"]])) == 6


def test_arbitrary_gateway_id_and_quarantined_storage_range(gateway):
    outside = telemetry("node_01", "9999-01-01T00:00:00Z")
    gateway.publish(json.dumps(outside))
    obj = telemetry("node_01")
    obj["gateway_id"] = '\n "\\,= unicode \u2603'
    gateway.publish(json.dumps(obj))
    rows = stored([obj["message_id"]], 6)
    assert gateway_value(rows[0]["gateway_id"]) == obj["gateway_id"]
    assert "QUARANTINED" in compose("logs", "--no-color", "consumer")


def test_m04_mixed_storage_types_and_idempotent_retry(gateway):
    bundle = ROOT.parent / "docs/contracts/m04"
    if not bundle.exists():
        bundle = ROOT / "tests/fixtures/m04"
    fields = {f["name"]: f for f in json.loads((bundle / "measurements.json").read_text())["measurements"]}
    objects = []
    stamp = telemetry("node_01")["timestamp"]
    for fixture in ("mixed-node01-core.json", "mixed-node01-extended.json", "diagnostics-only-node01.json"):
        obj = telemetry("node_01", stamp)
        obj["measurements"] = json.loads((bundle / "fixtures" / fixture).read_text())["measurements"]
        objects.append(obj)
    objects.append(telemetry("node_02", stamp))
    for obj in objects:
        gateway.publish(json.dumps(obj))
    ids = [obj["message_id"] for obj in objects]
    count = sum(len(obj["measurements"]) + 3 for obj in objects)
    rows = stored(ids, count)
    for obj in objects:
        own = {r["_field"]: r for r in rows if r["message_id"] == obj["message_id"]}
        for name, value in obj["measurements"].items():
            assert float(own[name]["_value"]) == value
            assert own[name]["_value_datatype"] == ("long" if fields[name]["influx_type"] == "integer" else "double")
        assert own["source_timestamp"]["_value"] == stamp
        assert own["source_message_id"]["_value"] == obj["message_id"]
        assert own["processed_at"]["_value"] == obj["processed_at"]
        assert gateway_value(own["processed_at"]["gateway_id"]) == obj["gateway_id"]
        assert own["processed_at"]["device_id"] == obj["device_id"]
    # Re-publish case variants and an already-serialized line after the exact
    # Influx-commit/before-local-mark crash window. Neither may add new points.
    for obj in objects:
        gateway.publish(json.dumps(dict(obj, message_id=obj["message_id"].upper())))
    from server.storage import line_protocol
    from server.validation import validate
    expected_line = line_protocol(validate(json.dumps(objects[0]).encode()))
    sql = "import sqlite3,sys; c=sqlite3.connect('/state/inbox.sqlite3'); row=c.execute('SELECT line FROM inbox WHERE device=? AND message=?',('node_01',sys.argv[1])).fetchone(); assert row[0]==sys.argv[2]; c.execute('UPDATE inbox SET delivered=0 WHERE device=? AND message=?',('node_01',sys.argv[1])); c.commit()"
    compose("exec", "-T", "consumer", "python", "-c", sql, ids[0], expected_line)
    compose("restart", "consumer")
    wait_for(lambda: "healthy" in compose("ps", "--format", "{{.Health}}", "consumer"))
    assert len(query(ids)) == count
