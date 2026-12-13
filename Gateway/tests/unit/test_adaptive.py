import copy
import json
import random
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from gateway.adaptive import Adaptive, NORMAL, PRESSURE
from gateway.config import load
from gateway.ingress import Ingress, Occupancy
from gateway.processing import Bucket, Processor
from scripts.node import payload


LOW = Occupancy(1, 25, 4, 100)
BAND = Occupancy(2, 50, 4, 100)
HIGH = Occupancy(3, 10, 4, 100)

@pytest.fixture
def clock():
    return SimpleNamespace(now=0.0)


@pytest.fixture
def adaptive_config(config):
    config["adaptive"]["enabled"] = True
    return config


@pytest.fixture
def worker(adaptive_config, clock):
    processor = Processor(adaptive_config, lambda _: "FORWARDED_CONFIRMED",
                          clock=lambda: clock.now, auto_forward=False)
    try:
        yield processor
    finally:
        processor.close()


def sample(worker, clock, times, occupancy):
    for now in times:
        clock.now = now
        worker.sample_ingress(lambda: occupancy)


def test_ARM01_static_profiles(config, tmp_path, monkeypatch):
    monkeypatch.setattr("gateway.processing.utc", lambda: "2026-12-14T10:00:00Z")
    raw = payload()
    wall = datetime.fromisoformat(json.loads(raw)["timestamp"]).timestamp()
    messages = [("bad", raw), ("node/unknown/data", raw), ("node/node_01/data", raw)]
    messages += [("node/node_01/data", b"{")] * 8
    messages += [("node/node_01/data", raw), ("node/node_01/data", b"{"),
                 ("node/node_01/data", payload(rng=random.Random(1)))]
    profiles = [{}, {"enabled": False, "reduced_tokens_per_second": "unused"}, config["adaptive"]]
    results = []
    for index, settings in enumerate(profiles):
        cfg = copy.deepcopy(config)
        if settings:
            cfg["adaptive"] = settings
        else:
            del cfg["adaptive"]
        cfg["replay"]["sqlite_path"] = str(tmp_path / f"static-{index}.sqlite3")
        clock = SimpleNamespace(now=0.0)
        p = Processor(cfg, None, clock=lambda: clock.now, wall=lambda: wall, auto_forward=False)
        try:
            assert p.adaptive is None
            reasons = [p.process(topic, data) for topic, data in messages[:-1]]
            clock.now = 0.2
            reasons.append(p.process(*messages[-1]))
            summary = p.summary()
            summary.pop("outbox")
            assert "adaptive" not in summary
            quotas = [(b.rate, b.burst, b.tokens) for b in p.buckets.values()]
            rows = p.outbox.db.execute("SELECT payload FROM outbox ORDER BY rowid").fetchall()
            results.append((reasons, summary, quotas, rows))
        finally:
            p.close()
    assert results[0] == results[1] == results[2]
    assert results[0][0] == ["INVALID_TOPIC", "UNKNOWN_DEVICE", "ACCEPTED"] + ["INVALID_JSON"] * 8 + [
        "REPLAY_DETECTED", "RATE_LIMIT_EXCEEDED", "ACCEPTED"]
    assert results[0][1]["accepted"] == len(results[0][3]) == 2
    assert results[0][2] == [(5.0, 10, 0.0), (5.0, 10, 10.0)]


def test_ARM02_configured_normal_rate_and_burst(adaptive_config, clock):
    adaptive_config["rate_limit"].update(tokens_per_second=4.0, burst_capacity=3)
    p = Processor(adaptive_config, None, clock=lambda: clock.now, auto_forward=False)
    try:
        sample(p, clock, range(5), LOW)
        assert p.adaptive.state == NORMAL
        for bucket in p.buckets.values():
            assert (bucket.rate, bucket.burst) == (4.0, 3)
            assert [bucket.take() for _ in range(4)] == [True, True, True, False]
        clock.now = 4.25
        assert all(bucket.take() and not bucket.take() for bucket in p.buckets.values())
    finally:
        p.close()


def test_ARM03_brief_pressure_and_invalid_gap(worker, clock):
    sample(worker, clock, [0, 1], HIGH)
    sample(worker, clock, [2], BAND)
    sample(worker, clock, [3], HIGH)
    sample(worker, clock, [4], None)
    sample(worker, clock, [8], HIGH)
    assert worker.adaptive.hold_from == 8
    assert worker.adaptive.state == NORMAL
    assert worker.adaptive.transition_count == 0


@pytest.mark.parametrize("occupancy", [Occupancy(4, 10, 4, 100), Occupancy(0, 100, 4, 100)],
                         ids=["slot-full", "byte-full"])
def test_ARM04_exact_pressure_boundary(adaptive_config, occupancy):
    controller = Adaptive(adaptive_config["adaptive"], 5.0, lambda: 0)
    for now in (0, 1, 2, 2.999):
        assert controller.observe(now, occupancy) is None
        assert controller.state == NORMAL
    assert controller.observe(3, occupancy) == NORMAL
    assert controller.state == PRESSURE
    assert controller.observe(4, occupancy) is None
    assert controller.transition_count == 1


def test_ARM05_enforce_reduced_rate(worker, clock):
    sample(worker, clock, range(4), HIGH)
    for device in worker.buckets:
        topic = f"node/{device}/data"
        assert [worker.process(topic, b"{") for _ in range(10)] == ["INVALID_JSON"] * 10
        assert worker.process(topic, b"{") == "RATE_LIMIT_EXCEEDED"
    clock.now = 3.25
    assert all(worker.process(f"node/{d}/data", b"{") == "RATE_LIMIT_EXCEEDED" for d in worker.buckets)
    clock.now = 3.5
    for device in worker.buckets:
        assert worker.process(f"node/{device}/data", b"{") == "INVALID_JSON"
        assert worker.process(f"node/{device}/data", b"{") == "RATE_LIMIT_EXCEEDED"


def test_ARM06_hysteresis_resets_both_holds(worker, clock):
    for now in range(6):
        sample(worker, clock, [now], HIGH if now % 2 == 0 else Occupancy(0, 74, 4, 100))
        assert worker.adaptive.state == NORMAL
    sample(worker, clock, range(6, 10), HIGH)
    for now in range(10, 32):
        sample(worker, clock, [now], LOW if now % 2 == 0 else Occupancy(0, 26, 4, 100))
        assert worker.adaptive.state == PRESSURE
    sample(worker, clock, [32], BAND)
    assert worker.adaptive.hold_from is None
    assert worker.adaptive.transition_count == 1


def test_ARM07_exact_recovery_boundary(worker, clock):
    sample(worker, clock, range(4), HIGH)
    sample(worker, clock, range(4, 14), LOW)
    assert worker.adaptive.state == PRESSURE
    assert all(b.rate == 2.0 for b in worker.buckets.values())
    sample(worker, clock, [14, 15], LOW)
    assert worker.adaptive.state == NORMAL
    assert all(b.rate == 5.0 for b in worker.buckets.values())
    assert worker.adaptive.transition_count == 2


def test_ARM08_piecewise_refill_and_clamp(clock):
    bucket = Bucket(5, 10, lambda: clock.now)
    for _ in range(9):
        assert bucket.take()
    bucket.set_rate(2, 0.4)
    assert (bucket.tokens, bucket.last, bucket.rate) == (3, 0.4, 2)
    clock.now = 0.9
    assert bucket.take()
    assert bucket.tokens == 3
    bucket.set_rate(5, 1.025)
    assert bucket.tokens == pytest.approx(3.25)
    clock.now = 1.125
    assert bucket.take()
    assert bucket.tokens == pytest.approx(2.75)

    nearly_full = Bucket(5, 10, lambda: clock.now)
    assert nearly_full.take()
    nearly_full.set_rate(2, 1.225)
    assert nearly_full.tokens == pytest.approx(9.5)
    nearly_full.set_rate(5, 1.725)
    assert nearly_full.tokens == 10
    idle = Bucket(5, 10, lambda: clock.now)
    idle.set_rate(2, 50)
    idle.set_rate(5, 60)
    assert idle.tokens == idle.burst == 10


def test_ARM09_isolated_balances_at_shared_transition(worker, clock):
    a, b = worker.buckets.values()
    assert all(a.take() for _ in range(10)) and not a.take()
    assert b.take()
    sample(worker, clock, range(3), HIGH)
    clock.now = 2.9
    assert all(a.take() for _ in range(10)) and not a.take()
    assert b.take()
    sample(worker, clock, [3], HIGH)
    assert (a.last, b.last) == (3, 3)
    assert (a.tokens, b.tokens) == pytest.approx((0.5, 9.5))
    assert worker.process("node/unknown/data", b"{") == "UNKNOWN_DEVICE"
    assert worker.process("node/node_01/data", b"{") == "RATE_LIMIT_EXCEEDED"
    assert worker.process("node/node_02/data", b"{") == "INVALID_JSON"


@pytest.mark.parametrize("state", [NORMAL, PRESSURE])
@pytest.mark.parametrize("invalid", [None, Occupancy(float("nan"), 0, 4, 100),
    Occupancy(-1, 0, 4, 100), Occupancy(5, 0, 4, 100), Occupancy(0, -1, 4, 100),
    Occupancy(0, 101, 4, 100), Occupancy(0, 0, 0, 100), Occupancy(0, 0, 4, 0)])
def test_ARM10_invalid_samples_reset_hold(worker, clock, state, invalid):
    if state == PRESSURE:
        sample(worker, clock, range(4), HIGH)
    rate = worker.adaptive.rate
    required = LOW if state == PRESSURE else HIGH
    sample(worker, clock, [4, 5], required)
    sample(worker, clock, [6], invalid)
    assert worker.adaptive.hold_from is None
    assert not worker.adaptive.summary()["sample_valid"]
    assert worker.adaptive.summary()["sample_observed_monotonic"] == 6
    assert worker.adaptive.state == state and all(b.rate == rate for b in worker.buckets.values())
    sample(worker, clock, [7], required)
    assert worker.adaptive.hold_from == 7


@pytest.mark.parametrize("state", [NORMAL, PRESSURE])
def test_ARM10_gap_and_sampling_error(worker, clock, state):
    if state == PRESSURE:
        sample(worker, clock, range(4), HIGH)
    rate = worker.adaptive.rate
    required = LOW if state == PRESSURE else HIGH
    sample(worker, clock, [4, 6], required)
    assert worker.adaptive.hold_from == 4  # Exactly twice the interval is continuous.
    clock.now = 6.5
    worker.sample_ingress(lambda: pytest.fail("Sample ran early"))
    sample(worker, clock, [8.01], required)
    assert worker.adaptive.hold_from == 8.01
    assert worker.adaptive.state == state and all(b.rate == rate for b in worker.buckets.values())
    assert worker.adaptive.summary()["sample_valid"]

    def failed_read():
        raise OSError("fixture sample unavailable")

    clock.now = 10
    worker.sample_ingress(failed_read)
    assert worker.adaptive.hold_from is None
    assert not worker.adaptive.summary()["sample_valid"]
    assert worker.adaptive.state == state


@pytest.mark.parametrize("state", [NORMAL, PRESSURE])
def test_ARM12_validation_and_durable_claims(worker, clock, state):
    if state == PRESSURE:
        sample(worker, clock, range(4), HIGH)
    topic = "node/node_01/data"
    raw = payload()
    denied = payload(rng=random.Random(1))
    assert worker.process(topic, raw, qos=0) == "SOURCE_QOS_NOT_SUPPORTED"
    assert worker.process(topic, raw, retain=True) == "RETAINED_PUBLICATION"
    assert worker.process(topic, payload("node_02")) == "DEVICE_ID_MISMATCH"
    assert worker.process("node/node_02/data", payload("node_02", scenario="sensor")) == "SENSOR_FIELDS_NOT_ALLOWED"
    for scenario in ("stale", "future"):
        assert worker.process(topic, payload(scenario=scenario)) == "TIMESTAMP_OUT_OF_WINDOW"
    assert worker.process(topic, raw) == "ACCEPTED"
    assert worker.process(topic, raw) == "REPLAY_DETECTED"
    assert [worker.process(topic, b"{") for _ in range(3)] == ["INVALID_JSON"] * 3
    assert worker.process(topic, denied) == "RATE_LIMIT_EXCEEDED"
    for table in ("replay", "outbox"):
        assert worker.outbox.db.execute(f"SELECT id FROM {table}").fetchall() == [(json.loads(raw)["message_id"],)]
    clock.now += 1
    assert worker.process(topic, denied) == "ACCEPTED"


@pytest.mark.parametrize("key,value", [
    ("enabled", '"true"'), ("reduced_tokens_per_second", "true"),
    ("reduced_tokens_per_second", '"2"'), ("reduced_tokens_per_second", "nan"),
    ("reduced_tokens_per_second", "0"), ("reduced_tokens_per_second", "5"),
    ("sample_interval_seconds", "0"), ("sample_interval_seconds", "inf"),
    ("high_ingress_fraction", "1.01"), ("low_ingress_fraction", "-0.01"), ("low_ingress_fraction", "0.75"),
    ("pressure_confirmation_seconds", "0.5"), ("recovery_confirmation_seconds", "-1"),
])
def test_enabled_configuration_validation(tmp_path, key, value):
    override = tmp_path / "invalid.toml"
    enabled = "" if key == "enabled" else "enabled=true\n"
    override.write_text(f"[adaptive]\n{enabled}{key}={value}\n")
    with pytest.raises(ValueError, match="[Aa]daptive"):
        load(override)


def test_adaptive_configuration_merge_and_disabled_compatibility(tmp_path, monkeypatch):
    common = Path("config/common.toml").read_text()
    schema = Path("config/node_data.schema.json").resolve()
    ca = Path(".local/runtime/mock-ca.crt").resolve()
    monkeypatch.chdir(tmp_path)
    Path("config").mkdir()
    Path("config/common.toml").write_text(common)
    override = Path("override.toml")
    endpoints = f"[validation]\nschema_path={json.dumps(str(schema))}\n[server_mqtt]\nca_cert_path={json.dumps(str(ca))}\n"
    override.write_text(endpoints)
    assert not load(override)["adaptive"]["enabled"]
    override.write_text(endpoints + "[adaptive]\nenabled=true\nlow_ingress_fraction=0\nhigh_ingress_fraction=1\n"
                        "pressure_confirmation_seconds=1\nrecovery_confirmation_seconds=1\n")
    cfg = load(override)
    assert cfg["adaptive"]["reduced_tokens_per_second"] == 2.0
    assert cfg["adaptive"]["sample_interval_seconds"] == 1.0
    override.write_text(override.read_text() + "[rate_limit]\ntokens_per_second=2\n")
    with pytest.raises(ValueError, match="below the normal rate"):
        load(override)
    override.write_text(endpoints + '[adaptive]\nenabled=false\nreduced_tokens_per_second="unused"\n')
    assert not load(override)["adaptive"]["enabled"]
    Path("config/common.toml").write_text(common.split("[adaptive]")[0] + "[replay]" + common.split("[replay]")[1])
    override.write_text(endpoints)
    assert "adaptive" not in load(override)


def test_ingress_snapshot_both_capacity_dimensions():
    message = SimpleNamespace(topic="a", payload=b"abc", qos=1, retain=False)
    slots = Ingress(20, 520, 1)
    size = Ingress(20, 260, 4)
    for ingress, cap in ((slots, Occupancy(1, 260, 1, 520)), (size, Occupancy(1, 260, 4, 260))):
        assert ingress.put(message)
        assert ingress.occupancy() == cap
        assert not ingress.put(message)
        assert ingress.occupancy() == cap
        assert ingress.get(0) == ("a", b"abc", 1, False)
        assert ingress.occupancy() == cap._replace(queued_messages=0, queued_bytes=0)
