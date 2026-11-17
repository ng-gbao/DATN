"""Approved contract through Processor, including refusal before durable acceptance."""

import json
import math
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest

from gateway.processing import Processor

BUNDLE = Path(__file__).resolve().parents[3] / "docs/contracts/m04"
if not BUNDLE.exists():
    BUNDLE = Path(__file__).parents[1] / "fixtures/m04"
MANIFEST = json.loads((BUNDLE / "measurements.json").read_text())
CATALOG = json.loads((BUNDLE / "fixtures/index.json").read_text())
FIELDS = {f["name"]: f for f in MANIFEST["measurements"]}


@pytest.fixture
def backend(config):
    now = datetime.fromisoformat(CATALOG["clock"].replace("Z", "+00:00")).timestamp()
    p = Processor(config, lambda _: pytest.fail("unit test must only enqueue"),
                  wall=lambda: now, auto_forward=False)
    try:
        yield p
    finally:
        p.close()


def packet(readings, device="node_01", **changes):
    obj = dict(device_id=device, message_id=str(uuid4()),
               timestamp="2026-01-01T00:00:00.120Z", measurements=readings)
    obj.update(changes)
    return json.dumps(obj).encode()


def process(p, raw, device="node_01"):
    if device in p.buckets:
        p.buckets[device].tokens = 10
    before = p.outbox.pending
    result = p.process(f"node/{device}/data", raw)
    assert p.outbox.pending == before + (result == "ACCEPTED")
    return result


def single(name, value):
    result = {name: value}
    field = FIELDS[name]
    if not field["physical_value"] and not field["diagnostics_only_anchor"]:
        result["bme280_available"] = 1
    return result


@pytest.mark.parametrize("case", [c for c in CATALOG["fixtures"] if c["envelope"] == "source"],
                         ids=lambda c: c["path"])
def test_catalog(backend, case):
    raw = (BUNDLE / "fixtures" / case["path"]).read_bytes()
    assert process(backend, raw, case["topic"].split("/")[1]) == case["expected"]["target"]


@pytest.mark.parametrize("name", FIELDS)
def test_every_bound_and_type(backend, name):
    f = FIELDS[name]
    low, high = f["minimum"], f["maximum"]
    for value, included in ((low, f["minimum_inclusive"]), (high, f["maximum_inclusive"])):
        assert process(backend, packet(single(name, value))) == ("ACCEPTED" if included else "SCHEMA_INVALID")
    for value in (math.nextafter(low, -math.inf), math.nextafter(high, math.inf),
                  True, False, None, "1", {}, [], math.inf, math.nan):
        assert process(backend, packet(single(name, value))) in {"SCHEMA_INVALID", "INVALID_JSON"}
    if f["json_type"] == "integer":
        assert process(backend, packet(single(name, low + 0.5))) == "SCHEMA_INVALID"
        assert process(backend, packet(single(name, float(low)))) == "ACCEPTED"
    else:
        assert process(backend, packet(single(name, math.nextafter(low, high)))) == "ACCEPTED"
        assert process(backend, packet(single(name, math.nextafter(high, low)))) == "ACCEPTED"
    if "enum" in f:
        for value in range(int(low), int(high) + 1):
            if value not in f["enum"]:
                assert process(backend, packet(single(name, value))) == "SCHEMA_INVALID"


@pytest.mark.parametrize("name", [n for n, f in FIELDS.items() if f["physical_value"]])
def test_every_physical_value_obeys_optional_flags(backend, name):
    f = FIELDS[name]
    value = (f["minimum"] + f["maximum"]) / 2
    if f["json_type"] == "integer":
        value = int(value)
    for flag in (f["sensor"] + "_present", f["sensor"] + "_available"):
        assert process(backend, packet({name: value, flag: 0})) == "SCHEMA_INVALID"
    assert process(backend, packet({name: value})) == "ACCEPTED"


@pytest.mark.parametrize("encoding", ["utf-16", "utf-32", "utf-8-sig"])
def test_encodings_rejected_before_claim(backend, encoding):
    raw = packet({"temperature_c": 20}).decode().encode(encoding)
    assert process(backend, raw) == "INVALID_JSON"
    assert backend.outbox.db.execute("SELECT count(*) FROM replay").fetchone()[0] == 0


def test_precise_numbers_and_committed_bytes(backend):
    raw = packet({"ina219_load_voltage_v": 15.0}).replace(b"15.0", b"15.9999999999999999999")
    assert process(backend, raw) == "ACCEPTED"
    stored = backend.outbox.head()[3]
    assert b"15.9999999999999999999" in stored.encode()
    assert json.loads(stored, parse_float=Decimal)["measurements"]["ina219_load_voltage_v"] < 16
    for literal in (b"2.0000000000000000001", b"1.9999999999999999999"):
        raw = packet({"aqi": 2.0}).replace(b"2.0", literal)
        assert process(backend, raw) == "SCHEMA_INVALID"


def test_legacy_precision_case_and_device_permissions(backend):
    for stamp in ("2026-01-01T00:00:00Z", "2026-01-01T00:00:00.123456789123Z"):
        raw = packet({"aqi": 2.0}, message_id=str(uuid4()).upper(), timestamp=stamp)
        assert process(backend, raw) == "ACCEPTED"
    assert process(backend, packet({"temperature_c": 20}, "node_02"), "node_02") == "SENSOR_FIELDS_NOT_ALLOWED"
    assert process(backend, packet({"aqi": 2.0}, "node_02"), "node_02") == "ACCEPTED"
    assert process(backend, packet({"aqi": 2}, "node_03"), "node_03") == "UNKNOWN_DEVICE"


@pytest.mark.parametrize("readings", [
    {"bme280_present": 0, "bme280_available": 1},
    {"ens160_status": 255, "ens160_available": 1},
    {"ina219_out_of_range": 1, "ina219_available": 1},
    {"aqi": 2, "ens160_status": 3},
    {"ina219_power_mw": 5, "ina219_out_of_range": 1},
    {"environment_sample_age_ms": 100},
    {"bme280_temperature_offset_c": -2},
    {"ens160_compensation_source_code": 1},
])
def test_semantic_failures(backend, readings):
    assert process(backend, packet(readings)) == "SCHEMA_INVALID"


def test_payload_size_and_invalid_calendar(backend):
    raw = packet({"temperature_c": 20})
    assert process(backend, raw + b" " * (2048 - len(raw))) == "ACCEPTED"
    assert process(backend, raw + b" " * (2049 - len(raw))) == "PAYLOAD_TOO_LARGE"
    assert process(backend, packet({"temperature_c": 20}, timestamp="2026-02-29T00:00:00Z")) == "SCHEMA_INVALID"
