"""Only runs inside --m04 verifier: real Node broker, Gateway process and Server stack."""

import json
import os
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import paho.mqtt.client as mqtt
import pytest
from server.telemetry import MEASUREMENTS
from test_grafana import grafana
from test_integration import ROOT, Peer, compose, gateway_value, query, stored, wait_for

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.environ.get("M04_GATEWAY_ROOT"),
        reason="requires isolated --m04 verifier",
    ),
]


def source(name="mixed-node01-core.json"):
    obj = json.loads((ROOT / "tests/fixtures/m04/fixtures" / name).read_text())
    obj.update(
        message_id=str(uuid4()).upper(),
        timestamp=datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z"),
    )
    return obj


class GatewayProcess:
    def __init__(self):
        self.root = Path(os.environ["M04_GATEWAY_ROOT"])
        self.process = None
        self.handle = None
        self.private = self.root.parent
        self.credentials = json.loads((self.private / "credentials.json").read_text())
        self.start()

    def start(self):
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("GW_LOCAL_MQTT_", "GW_SERVER_MQTT_", "GW_RUN_SYSTEMD"))
        }
        env.update(
            PYTHONPATH=str(self.root / "src"),
            GW_LOCAL_MQTT_USERNAME="gateway_local",
            GW_LOCAL_MQTT_PASSWORD=self.credentials["gateway_local"],
            GW_SERVER_MQTT_USERNAME="gateway",
            GW_SERVER_MQTT_PASSWORD=(ROOT / "secrets/gateway_password")
            .read_text()
            .strip(),
        )
        self.handle = (self.private / "gateway-process.log").open("a")
        self.process = subprocess.Popen(
            [
                os.environ["M04_GATEWAY_PYTHON"],
                "-B",
                "-m",
                "gateway",
                "--config",
                "config/m04.toml",
            ],
            cwd=self.root,
            env=env,
            stdout=self.handle,
            stderr=subprocess.STDOUT,
        )
        wait_for(
            lambda: self.process.poll() is not None
            or self.summary().get("health", {}).get("status") == "ready",
            40,
        )
        assert self.process.poll() is None, (
            "Gateway failed; inspect private isolated process log"
        )

    def summary(self):
        try:
            value = json.loads((self.root / ".local/logs/m04.summary.json").read_text())
            return value if value.get("process_id") == self.process.pid else {}
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def events(self):
        path = self.root / ".local/logs/m04.jsonl"
        return (
            [json.loads(line) for line in path.read_text().splitlines()]
            if path.exists()
            else []
        )

    def reason(self, reason):
        return sum(
            e.get("count", 1) for e in self.events() if e["reason_code"] == reason
        )

    def stop(self, kill=False):
        if self.process and self.process.poll() is None:
            self.process.kill() if kill else self.process.terminate()
            self.process.wait(15)
        if self.handle:
            self.handle.close()

    def pending(self):
        with sqlite3.connect(
            "file:" + str(self.root / ".local/state/replay.sqlite3") + "?mode=ro",
            uri=True,
        ) as db:
            return dict(db.execute("SELECT id,payload FROM outbox"))

    def send(
        self,
        obj,
        *,
        qos=1,
        retain=False,
        topic=None,
        user=None,
        password=None,
        expect_auth=True,
    ):
        device = obj.get("device_id", "node_01") if isinstance(obj, dict) else "node_01"
        user = user or device
        connection = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="m04-node-" + uuid4().hex,
            protocol=mqtt.MQTTv311,
        )
        connection.username_pw_set(
            user,
            password
            if password is not None
            else self.credentials.get(user, "unregistered-test-account"),
        )
        ready = threading.Event()
        result = []
        connection.on_connect = lambda c, u, f, r, p: (
            result.append(r.is_failure),
            ready.set(),
        )
        connection.connect("127.0.0.1", int(os.environ["NODE_MQTT_PORT"]), 15)
        connection.loop_start()
        try:
            assert ready.wait(5)
            if not expect_auth:
                assert result == [True]
                return
            assert result == [False]
            raw = json.dumps(obj, allow_nan=False) if isinstance(obj, dict) else obj
            info = connection.publish(
                topic or f"node/{device}/data", raw, qos=qos, retain=retain
            )
            if not retain:
                info.wait_for_publish(5)
                assert info.is_published()
            else:
                time.sleep(0.2)
        finally:
            connection.disconnect()
            connection.loop_stop()
        time.sleep(0.25)  # Stay below the unchanged default per-device rate limit.


@pytest.fixture(scope="module")
def pipeline():
    gateway = GatewayProcess()
    try:
        yield gateway
    finally:
        gateway.stop()


@pytest.mark.parametrize(
    "name",
    [
        "legacy-node01.json",
        "legacy-node02.json",
        "mixed-node01-core.json",
        "partial",
        "mixed-node01-extended.json",
        "diagnostics-only-node01.json",
    ],
)
def test_actual_pipeline_profiles_storage_and_event_identity(pipeline, name):
    obj = source("mixed-node01-core.json" if name == "partial" else name)
    if name == "partial":
        obj["measurements"] = {"aht2x_temperature_c": 25.2, "ina219_current_ma": -12.5}
    pipeline.send(obj)
    rows = stored([obj["message_id"]], len(obj["measurements"]) + 3)
    fields = {r["_field"]: r for r in rows}
    assert fields["source_message_id"]["_value"] == obj["message_id"]
    assert fields["source_timestamp"]["_value"] == obj["timestamp"]
    assert {r["device_id"] for r in rows} == {obj["device_id"]}
    assert {gateway_value(r["gateway_id"]) for r in rows} == {"gw_m04_isolated"}
    for key, value in obj["measurements"].items():
        assert float(fields[key]["_value"]) == value
        assert fields[key]["_value_datatype"] == (
            "long" if MEASUREMENTS[key]["influx_type"] == "integer" else "double"
        )
        assert datetime.fromisoformat(fields[key]["_time"]) == datetime.fromisoformat(
            obj["timestamp"]
        )
    assert set(fields) == set(obj["measurements"]) | {
        "source_message_id",
        "source_timestamp",
        "processed_at",
    }


@pytest.mark.parametrize(
    "case,reason",
    [
        ("json", "INVALID_JSON"),
        ("unknown", "SCHEMA_INVALID"),
        ("unauthorized", "SENSOR_FIELDS_NOT_ALLOWED"),
        ("topic", "DEVICE_ID_MISMATCH"),
        ("time", "SCHEMA_INVALID"),
        ("qos0", "SOURCE_QOS_NOT_SUPPORTED"),
    ],
)
def test_pipeline_rejects_before_outbox_and_storage(pipeline, case, reason):
    obj = source()
    raw = obj
    if case == "json":
        raw = "{broken"
    if case == "unknown":
        obj["measurements"]["surprise"] = 1
    if case == "unauthorized":
        obj.update(device_id="node_02", measurements={"temperature_c": 25})
    if case == "topic":
        obj["device_id"] = "node_02"
    if case == "time":
        obj["timestamp"] = "2026-01-01T00:00:00+00:00"
    before = pipeline.reason(reason)
    pipeline.send(
        raw,
        qos=0 if case == "qos0" else 1,
        topic="node/node_01/data" if case == "topic" else None,
        user="node_01" if case == "topic" else None,
    )
    wait_for(lambda: pipeline.reason(reason) > before)
    assert obj["message_id"].lower() not in pipeline.pending()
    assert query([obj["message_id"]]) == []


def test_pipeline_auth_acl_retain_and_registered_identity(pipeline):
    obj = source()
    pipeline.send(obj, password="invalid-private-test-password", expect_auth=False)
    pipeline.send(obj, user="node_03", expect_auth=False)
    pipeline.send(obj, topic="node/node_02/data")
    pipeline.send(obj, retain=True)
    time.sleep(0.3)
    assert query([obj["message_id"]]) == []
    assert "Denied PUBLISH" in compose("logs", "--no-color", "node-broker")
    pipeline.send(obj)
    stored([obj["message_id"]], len(obj["measurements"]) + 3)


def test_gateway_outage_sigkill_recovery_replay_and_server_dedup(pipeline):
    objects = [source() for _ in range(3)]
    objects[1]["timestamp"] = objects[0]["timestamp"]  # distinct same-device UUIDs/time
    wait_for(lambda: not pipeline.pending())
    compose("stop", "mosquitto")
    try:
        for obj in objects:
            pipeline.send(obj)
        wait_for(lambda: len(pipeline.pending()) == 3)
        pending = pipeline.pending()
        pipeline.stop(kill=True)
        assert pipeline.pending() == pending
        compose("start", "mosquitto")
        pipeline.start()
        rows = stored(
            [o["message_id"] for o in objects],
            sum(len(o["measurements"]) + 3 for o in objects),
        )
        wait_for(lambda: not pipeline.pending())
        assert len({r["message_id"] for r in rows}) == 3
        for obj in objects:
            original = json.loads(pending[obj["message_id"].lower()])
            own = {
                r["_field"]: r
                for r in rows
                if r["message_id"] == obj["message_id"].lower()
            }
            assert own["processed_at"]["_value"] == original["processed_at"]
            assert own["source_timestamp"]["_value"] == obj["timestamp"]
        before = pipeline.reason("REPLAY_DETECTED")
        pipeline.send({**objects[0], "message_id": objects[0]["message_id"].lower()})
        wait_for(lambda: pipeline.reason("REPLAY_DETECTED") > before)
        # A repeated MQTT upstream delivery must also hit the durable Server inbox key.
        peer = Peer()
        try:
            peer.publish(pending[objects[0]["message_id"].lower()])
        finally:
            peer.close()
        compose("restart", "consumer")
        wait_for(
            lambda: "healthy" in compose("ps", "--format", "{{.Health}}", "consumer")
        )
        assert len(query([o["message_id"] for o in objects])) == len(rows)
    finally:
        compose("start", "mosquitto")


def test_m04_dashboard_all_queries_and_device_selection(pipeline):
    for name in ("mixed-node01-extended.json", "legacy-node02.json"):
        obj = source(name)
        pipeline.send(obj)
        stored([obj["message_id"]], len(obj["measurements"]) + 3)
    dashboard = grafana("/api/dashboards/uid/m04-telemetry")["dashboard"]
    assert any(v["name"] == "device" for v in dashboard["templating"]["list"])
    now = int(time.time() * 1000)
    for device in ("node_01", "node_02"):
        queries = [
            {
                **p["targets"][0],
                "refId": str(p["id"]),
                "intervalMs": 1000,
                "maxDataPoints": 100,
                "query": p["targets"][0]["query"].replace("${device}", device),
            }
            for p in dashboard["panels"]
        ]
        results = grafana(
            "/api/ds/query",
            {"queries": queries, "from": str(now - 900000), "to": str(now + 1000)},
        )["results"]
        assert len(results) == len(queries)
        for result in results.values():
            assert not result.get("error"), result
        if device == "node_01":
            for result in results.values():
                assert any(
                    values
                    for frame in result.get("frames", [])
                    for values in frame.get("data", {}).get("values", [])
                )
