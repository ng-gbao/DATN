"""Approved fixtures and field boundaries through the real Server validator/writer."""

import json
import math
from pathlib import Path
from uuid import uuid4

import pytest

from server.storage import Inbox, line_protocol
from server.telemetry import DEVICES, MEASUREMENTS
from server.validation import InvalidMessage, validate

BUNDLE = Path(__file__).resolve().parents[2] / "docs/contracts/m04"
if not BUNDLE.exists():
    BUNDLE = Path(__file__).parent / "fixtures/m04"
MANIFEST = json.loads((BUNDLE / "measurements.json").read_text())
CATALOG = json.loads((BUNDLE / "fixtures/index.json").read_text())
FIELDS = {f["name"]: f for f in MANIFEST["measurements"]}


def forwarded(raw):
    # Preserve duplicate members and exact source bytes in the hypothetical
    # projection. Invalid source metadata/topic do not reach Server in reality.
    if b'"gateway_id"' in raw:
        obj = json.loads(raw)
        obj.update(gateway_id="gw_01", processed_at="2026-01-01T00:00:00.145Z")
        return json.dumps(obj).encode()
    return b'{"gateway_id":"gw_01","processed_at":"2026-01-01T00:00:00.145Z",' + raw.lstrip()[1:]


def packet(readings, device="node_01"):
    return json.dumps(dict(
        device_id=device, gateway_id="gw_01", message_id=str(uuid4()),
        timestamp="2026-01-01T00:00:00.120Z", processed_at="2026-01-01T00:00:00.145Z",
        measurements=readings,
    )).encode()


def single(name, value):
    readings = {name: value}
    f = FIELDS[name]
    if not f["physical_value"] and not f["diagnostics_only_anchor"]:
        readings["bme280_available"] = 1
    return readings


@pytest.mark.parametrize("case", CATALOG["fixtures"], ids=lambda c: c["path"])
def test_catalog(case):
    raw = (BUNDLE / "fixtures" / case["path"]).read_bytes()
    if case["envelope"] == "source":
        raw = forwarded(raw)
    # Source-only failures cannot be reconstructed at this hop. The approved
    # catalog documents these projection exceptions; no arrival freshness rule.
    accepted = case["expected"]["target"] == "ACCEPTED" or case["path"] in {
        "invalid/topic-device-mismatch.json", "invalid/source-gateway-metadata.json",
        "invalid/expired-timestamp.json", "invalid/future-timestamp.json",
    }
    if accepted:
        validate(raw)
    else:
        with pytest.raises(InvalidMessage):
            validate(raw)


@pytest.mark.parametrize("name", FIELDS)
def test_every_field_bound_and_type(name):
    f = FIELDS[name]
    low, high = f["minimum"], f["maximum"]
    for value, included in ((low, f["minimum_inclusive"]), (high, f["maximum_inclusive"])):
        raw = packet(single(name, value))
        if included:
            validate(raw)
        else:
            with pytest.raises(InvalidMessage):
                validate(raw)
    for value in (math.nextafter(low, -math.inf), math.nextafter(high, math.inf),
                  True, False, None, "1", {}, [], math.inf, math.nan):
        with pytest.raises(InvalidMessage):
            validate(packet(single(name, value)))
    if f["json_type"] == "integer":
        with pytest.raises(InvalidMessage):
            validate(packet(single(name, low + 0.5)))
        validate(packet(single(name, float(low))))
    else:
        validate(packet(single(name, math.nextafter(low, high))))
        validate(packet(single(name, math.nextafter(high, low))))
    if "enum" in f:
        for value in range(int(low), int(high) + 1):
            if value not in f["enum"]:
                with pytest.raises(InvalidMessage):
                    validate(packet(single(name, value)))


@pytest.mark.parametrize("readings", [
    {"temperature_c": 20, "bme280_available": 0},
    {"aht2x_temperature_calibrated_c": 20, "aht2x_present": 0},
    {"ens160_present": 0, "ens160_available": 1},
    {"aqi": 2, "ens160_status": 1},
    {"ens160_available": 1, "ens160_status": 255},
    {"ina219_supply_voltage_v": 3.3, "ina219_out_of_range": 1},
    {"ina219_available": 1, "ina219_out_of_range": 1},
    {"environment_sample_age_ms": 10},
    {"bme280_temperature_offset_c": -2},
    {"ens160_compensation_source_code": 1},
])
def test_diagnostic_contradictions(readings):
    with pytest.raises(InvalidMessage):
        validate(packet(readings))


@pytest.mark.parametrize("encoding", ["utf-16", "utf-32", "utf-8-sig"])
def test_strict_encoding(encoding):
    with pytest.raises(InvalidMessage):
        validate(packet({"aqi": 2}).decode().encode(encoding))


def test_field_types_across_devices_and_registration(monkeypatch):
    for device in ("node_01", "node_02"):
        obj = validate(packet({"aqi": 2.0}, device))
        assert "aqi=2i" in line_protocol(obj)
    monkeypatch.setitem(DEVICES, "node_03", list(MEASUREMENTS))
    obj = validate(packet({"temperature_c": 26.4, "aqi": 2.0, "ina219_current_ma": -25}, "node_03"))
    line = line_protocol(obj)
    assert "temperature_c=26.4" in line and "aqi=2i" in line and "ina219_current_ma=-25.0" in line


def test_mixed_inbox_identity_and_restart(tmp_path):
    source = json.loads((BUNDLE / "fixtures/mixed-node01-extended.json").read_text())
    obj = validate(forwarded(json.dumps(source).encode()))
    obj["message_id"] = obj["message_id"].upper()
    path = tmp_path / "inbox.sqlite3"
    inbox = Inbox(path)
    assert inbox.accept(obj)
    row = inbox.pending()
    assert row[2] == line_protocol(obj)
    inbox.close()
    inbox = Inbox(path)
    assert not inbox.accept(dict(obj, message_id=obj["message_id"].lower(), measurements={"aqi": 5}))
    assert inbox.pending() == row
    assert inbox.accept(dict(obj, message_id=str(uuid4())))
    inbox.close()


@pytest.mark.parametrize("device", ["node_01", "node_02"])
@pytest.mark.parametrize("stamp", ["2000-02-29T00:00:00Z", "2000-02-29T00:00:00.123456789123Z"])
def test_legacy_precision_and_uppercase_uuid(device, stamp):
    obj = json.loads(packet({"aqi": 2.0}, device))
    obj.update(message_id=obj["message_id"].upper(), timestamp=stamp)
    decoded = validate(json.dumps(obj).encode())
    assert decoded["message_id"] == obj["message_id"]
    assert decoded["timestamp"] == stamp
    assert "aqi=2i" in line_protocol(decoded)


@pytest.mark.parametrize("literal", ["2.0000000000000000001", "1.9999999999999999999"])
def test_fractional_integer_cannot_round_to_valid(literal):
    with pytest.raises(InvalidMessage):
        validate(packet({"aqi": 2.0}).replace(b"2.0", literal.encode()))
