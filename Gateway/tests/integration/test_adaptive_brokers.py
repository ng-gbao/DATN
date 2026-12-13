"""Adaptive admission with isolated MQTT/TLS and temporary durable state."""
import json
import random
import sqlite3
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

import pytest

from gateway.ingress import Ingress
from gateway.mqtt import Connection, Forwarder, configured
from gateway.processing import Processor
from scripts.node import payload
from scripts.outbox_test_support import Relay
from tests.conftest import wait_for


TOPIC = "node/node_01/data"


@pytest.fixture
def broker_worker(config, credentials, brokers, monkeypatch):
    config["adaptive"]["enabled"] = True
    config["rate_limit"]["burst_capacity"] = 1
    section = config["server_mqtt"]
    local = config["local_mqtt"]
    for settings, user in ((section, "gateway_server"), (local, "gateway_local")):
        monkeypatch.setenv(settings["username_env"], user)
        monkeypatch.setenv(settings["password_env"], credentials[user])
    ingress = Ingress(config["validation"]["max_payload_bytes"], config["ingress"]["max_queue_bytes"], 3)
    clock = SimpleNamespace(now=0.)
    received = []
    with ExitStack() as stack:
        receiver = Connection("127.0.0.1", section["port"], "receiver", credentials["receiver"],
                              section["ca_cert_path"], lambda m: received.append(m.payload), section["topic"])
        stack.callback(receiver.close)
        assert receiver.start()
        relay = Relay(section["port"])
        stack.callback(relay.close)
        forward = Forwarder(dict(section, port=relay.port, publish_ack_timeout_seconds=0.2))
        stack.callback(forward.close)
        assert forward.ready()
        subscriber = configured(local, on_message=ingress.put, topic=local["topic"])
        stack.callback(subscriber.close)
        assert subscriber.start()
        node = Connection("127.0.0.1", local["port"], "node_01", credentials["node_01"])
        stack.callback(node.close)
        assert node.start()
        yield SimpleNamespace(config=config, ingress=ingress, clock=clock, node=node, forward=forward,
                              rng=random.Random(72),
                              received=received, relay=relay)


def processor_for(fixture):
    return Processor(fixture.config, fixture.forward, clock=lambda: fixture.clock.now, auto_forward=False)


def enqueue(fixture, raw):
    assert fixture.node.publish(TOPIC, raw) == "FORWARDED_CONFIRMED"


def fill_and_sample(fixture, processor, start):
    for _ in range(3):
        enqueue(fixture, payload(rng=fixture.rng))
    wait_for(lambda: fixture.ingress.occupancy().queued_messages == 3)
    for now in range(start, start + 4):
        fixture.clock.now = now
        processor.sample_ingress(fixture.ingress.occupancy)


def stored_rows(processor):
    return processor.outbox.db.execute(
        "SELECT id, CAST(payload AS BLOB), accepted_at FROM outbox ORDER BY rowid").fetchall()


def assert_accounting(snapshot):
    assert snapshot["received"] == snapshot["accepted"] + sum(snapshot["rejected_by_reason"].values())
    assert snapshot["recovered_pending"] + snapshot["accepted"] == (
        snapshot["forwarded_confirmed"] + snapshot["outbox"]["pending"])


def test_ARM11_restart_in_pressure_preserves_replay_and_outbox(broker_worker):
    h = broker_worker
    raw = payload(rng=h.rng)
    p = processor_for(h)
    try:
        enqueue(h, raw)
        assert p.process(*h.ingress.get(2)) == "ACCEPTED"
        fill_and_sample(h, p, 0)
        assert p.summary()["adaptive"]["state"] == "PRESSURE"
        assert p.process(*h.ingress.get(2)) == "ACCEPTED"
        assert p.process(*h.ingress.get(2)) == "RATE_LIMIT_EXCEEDED"
        assert p.summary()["adaptive"]["rate_limit_rejected_in_pressure"] == 1
        committed = stored_rows(p)
        replay = p.outbox.db.execute("SELECT * FROM replay ORDER BY id").fetchall()
    finally:
        p.close()

    # Reopen SQLite with fresh process-local monotonic time, quotas and counters.
    h.clock.now = 100
    p = processor_for(h)
    try:
        startup = p.summary()
        assert startup["adaptive"] == {
            "state": "NORMAL", "effective_tokens_per_second": 5.0, "slot_fraction": None,
            "byte_fraction": None, "pressure_fraction": None, "sample_valid": False,
            "sample_observed_monotonic": None, "sample_age_seconds": None, "transition_count": 0,
            "pressure_seconds": 0., "rate_limit_rejected_in_pressure": 0}
        assert all(b.tokens == b.burst == 1 and b.rate == 5.0 and b.last == 100 for b in p.buckets.values())
        assert startup["accepted"] == startup["received"] == startup["forwarded_confirmed"] == 0
        assert startup["recovered_pending"] == len(committed) == 2
        assert stored_rows(p) == committed
        assert p.outbox.db.execute("SELECT * FROM replay ORDER BY id").fetchall() == replay
        assert p.process(TOPIC, raw) == "REPLAY_DETECTED"
        assert p.drain(paced=False) == "FORWARDED_CONFIRMED"
        wait_for(lambda: len(h.received) == 2)
        assert h.received == [row[1] for row in committed]
        assert_accounting(p.summary())
    finally:
        p.close()


def test_ARM13_ARM15_transition_events_accounting_and_retained_bytes(broker_worker):
    h = broker_worker
    p = processor_for(h)
    try:
        raw = payload(rng=h.rng)
        enqueue(h, raw)
        enqueue(h, payload(rng=h.rng))
        assert p.process(*h.ingress.get(2)) == "ACCEPTED"
        assert p.process(*h.ingress.get(2)) == "RATE_LIMIT_EXCEEDED"
        original = stored_rows(p)
        assert json.loads(original[0][1])["timestamp"] == json.loads(raw)["timestamp"]
        assert_accounting(p.summary())

        h.relay.drop_responses = True
        assert p.drain() == "FORWARD_TIMEOUT"
        assert stored_rows(p) == original
        assert p.summary()["forwarded_confirmed"] == 0
        h.relay.offline()
        wait_for(lambda: not h.forward.ready())

        fill_and_sample(h, p, 0)
        pressure = p.summary()["adaptive"]
        assert pressure["state"] == "PRESSURE" and pressure["effective_tokens_per_second"] == 2.0
        assert pressure["sample_valid"] and pressure["sample_observed_monotonic"] == 3
        assert pressure["sample_age_seconds"] == pressure["pressure_seconds"] == 0
        assert pressure["transition_count"] == pressure["slot_fraction"] == pressure["pressure_fraction"] == 1
        assert pressure["byte_fraction"] == h.ingress.occupancy().queued_bytes / h.ingress.max_bytes
        enqueue(h, payload(rng=h.rng))
        wait_for(lambda: h.ingress.summary()["drops_by_reason"] == {"INGRESS_QUEUE_FULL": 1})
        for reason, count in h.ingress.rejected().items():
            p.reject_ingress(reason, count)
        assert [p.process(*h.ingress.get(2)) for _ in range(3)] == ["ACCEPTED", "RATE_LIMIT_EXCEEDED",
                                                                   "RATE_LIMIT_EXCEEDED"]
        snapshot = p.summary()
        assert snapshot["adaptive"]["rate_limit_rejected_in_pressure"] == 2
        assert snapshot["rejected_by_reason"] == {"RATE_LIMIT_EXCEEDED": 3, "INGRESS_QUEUE_FULL": 1}
        assert_accounting(snapshot)
        committed = stored_rows(p)
        assert committed[:1] == original

        h.clock.now = 3.5
        stable = p.adaptive.summary(include_timing=False)
        timed = p.summary()["adaptive"]
        assert timed["sample_age_seconds"] == timed["pressure_seconds"] == 0.5
        assert p.adaptive.summary(include_timing=False) == stable
        for now in range(4, 15):
            h.clock.now = now
            p.sample_ingress(h.ingress.occupancy)
        assert stored_rows(p) == committed
        final = p.summary()["adaptive"]
        assert final["state"] == "NORMAL" and final["effective_tokens_per_second"] == 5.0
        assert final["pressure_seconds"] == 11 and final["transition_count"] == 2
        assert final["sample_valid"] and final["sample_observed_monotonic"] == 14
        assert final["slot_fraction"] == final["byte_fraction"] == final["pressure_fraction"] == 0

        log = Path(h.config["logging"]["log_path"])
        events = [json.loads(line) for line in log.read_text().splitlines()]
        transitions = [e for e in events if e["outcome"] == "adaptive_transition"]
        assert [(e["previous_state"], e["state"], e["reason_code"], e["effective_tokens_per_second"])
                for e in transitions] == [("NORMAL", "PRESSURE", "INGRESS_PRESSURE_CONFIRMED", 2.0),
                                           ("PRESSURE", "NORMAL", "INGRESS_RECOVERY_CONFIRMED", 5.0)]
        for event, summary in zip(transitions, (pressure, final)):
            assert all(event[key] == summary[key] for key in (
                "slot_fraction", "byte_fraction", "pressure_fraction", "sample_observed_monotonic"))
        assert all(e["outcome"] in {"adaptive_transition", "accepted", "rejected", "forward_failed"}
                   for e in events)
        h.relay.drop_responses = False
        h.relay.enabled = True
        wait_for(h.forward.ready)
        assert p.drain(paced=False) == "FORWARDED_CONFIRMED"
        wait_for(lambda: all(row[1] in h.received for row in committed))
        assert set(h.received) == {row[1] for row in committed}
        snapshot = p.summary()
        assert snapshot["delivery_attempts"] == 3 and snapshot["retry_attempts"] == snapshot["forward_failed"] == 1
        assert snapshot["forwarded_confirmed"] == 2 and snapshot["outbox"]["pending"] == 0
        assert_accounting(snapshot)
    finally:
        p.close()


def test_ARM14_upstream_outage_with_low_ingress(harness):
    h = harness
    h.stop()
    upstream = h.config["server_mqtt"]["port"]
    relay = Relay(upstream)
    config = h.file.read_text().replace(f"port={upstream}", f"port={relay.port}")
    h.file.write_text(config + "\n[adaptive]\nenabled=true\nsample_interval_seconds=0.1\n")
    try:
        h.start()
        wait_for(lambda: h.summary().get("health", {}).get("status") == "ready")
        relay.offline()
        h.brokers.stop("server")
        wait_for(lambda: h.summary().get("health", {}).get("status") == "degraded")
        first = h.summary()["adaptive"]["sample_observed_monotonic"]
        rng = random.Random(72)
        raws = [payload(rng=rng), payload("node_02", rng)]
        for device, raw in zip(("node_01", "node_02"), raws):
            h.send(device, raw)
        # Observe a low-ingress outage longer than the configured pressure hold.
        wait_for(lambda: h.summary().get("outbox", {}).get("pending") == 2 and
                 h.summary()["adaptive"]["sample_observed_monotonic"] - first >= 3, timeout=8)
        snapshot = h.summary()
        adaptive = snapshot["adaptive"]
        assert adaptive["state"] == "NORMAL" and adaptive["transition_count"] == 0
        assert adaptive["sample_valid"] and adaptive["pressure_fraction"] <= 0.25
        assert not h.received and snapshot["forwarded_confirmed"] == 0
        assert_accounting(snapshot)
        with sqlite3.connect(h.config["replay"]["sqlite_path"]) as db:
            stored = db.execute("SELECT id FROM outbox ORDER BY rowid").fetchall()
        expected = [json.loads(raw)["message_id"] for raw in raws]
        assert stored == [(mid,) for mid in expected]

        h.brokers.start("server")
        wait_for(h.receiver.ready.is_set, timeout=20)
        relay.enabled = True
        wait_for(lambda: h.summary().get("forwarded_confirmed") == 2, timeout=20)
        wait_for(lambda: len(h.received) == 2)
        snapshot = h.summary()
        assert snapshot["adaptive"]["state"] == "NORMAL" and snapshot["adaptive"]["transition_count"] == 0
        assert [item["message_id"] for item in h.received] == expected
        assert snapshot["outbox"]["pending"] == 0
        assert all(e["outcome"] != "adaptive_transition" for e in h.events())
        assert_accounting(snapshot)
    finally:
        h.brokers.start("server")
        h.stop()
        relay.close()
