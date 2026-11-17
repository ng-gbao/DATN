import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts.mock_gateway import telemetry
from server.consumer import Consumer
from server.storage import Inbox, event_ns, line_protocol
from server.validation import InvalidMessage, validate


def encoded(obj):
    return json.dumps(obj).encode()


@pytest.mark.parametrize("device", ["node_01", "node_02"])
def test_valid_devices(device):
    obj = telemetry(device)
    obj["timestamp"] = "2000-02-29T12:30:00.123456789123Z"
    assert validate(encoded(obj))["device_id"] == device  # no receipt freshness limit


@pytest.mark.parametrize(
    "change",
    [
        {"device_id": "node_03"},
        {"device_id": "node_1"},
        {"device_id": []},
        {"gateway_id": 4},
        {"message_id": "12345678-1234-1234-9234-123456789abc"},
        {"message_id": "12345678-1234-4234-7234-123456789abc"},
        {"message_id": "12345678123442349234123456789abc"},
        {"timestamp": "2026-11-14T10:00:00+00:00"},
        {"timestamp": "2026-11-14t10:00:00z"},
        {"timestamp": "2026-02-29T10:00:00Z"},
        {"timestamp": "2026-11-14T10:00Z"},
        {"timestamp": "20261114T10:00:00Z"},
        {"timestamp": "2026-11-14T10:00:60Z"},
        {"processed_at": "2026-11-14T10:00:00Z"},
        {"processed_at": "2026-11-14T10:00:00.12Z"},
        {"measurements": {}},
        {"measurements": []},
        {"device_id": "node_02", "measurements": {"temperature_c": 20}},
        {"measurements": {"humidity_pct": True}},
        {"measurements": {"humidity_pct": None}},
        {"measurements": {"temperature_c": "20"}},
        {"measurements": {"humidity_pct": 101}},
        {"measurements": {"temperature_c": -40.1}},
        {"extra": 1},
    ],
)
def test_invalid_contract(change):
    obj = telemetry("node_01")
    obj.update(change)
    with pytest.raises(InvalidMessage):
        validate(encoded(obj))


@pytest.mark.parametrize(
    "raw",
    [
        b"{",
        b"[]",
        b"null",
        b"\xff",
        b'{"a":1,"a":2}',
        b'{"a":NaN}',
        b'{"a":Infinity}',
        b"[" * 2000,
        b'{"a":1e999999999999999999999999999999}',
    ],
)
def test_invalid_json(raw):
    with pytest.raises(InvalidMessage):
        validate(raw)


def test_duplicate_nested_keys():
    raw = encoded(telemetry("node_01")).replace(
        b'"temperature_c": 26.4', b'"temperature_c": 26.4, "temperature_c": 20'
    )
    with pytest.raises(InvalidMessage):
        validate(raw)


@pytest.mark.parametrize(
    "key,low,high",
    [
        ("temperature_c", -40, 85),
        ("humidity_pct", 0, 100),
        ("pressure_hpa", 300, 1100),
        ("aqi", 1, 5),
        ("tvoc_ppb", 0, 65000),
        ("eco2_ppm", 400, 65000),
    ],
)
def test_inclusive_bounds_and_types(key, low, high):
    obj = telemetry("node_01" if key.endswith(("_c", "_pct", "_hpa")) else "node_02")
    for value in (low, high, float(low)):
        obj["measurements"] = {key: value}
        validate(encoded(obj))
    obj["measurements"] = {key: low - 1}
    with pytest.raises(InvalidMessage):
        validate(encoded(obj))
    if obj["device_id"] == "node_02":
        obj["measurements"] = {key: low + 0.5}
        with pytest.raises(InvalidMessage):
            validate(encoded(obj))


def test_missing_field():
    obj = telemetry("node_01")
    del obj["processed_at"]
    with pytest.raises(InvalidMessage):
        validate(encoded(obj))


def test_persistent_idempotency_and_first_payload_wins(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    first = validate(encoded(telemetry("node_01")))
    inbox = Inbox(path)
    assert inbox.accept(first)
    row = inbox.pending()
    inbox.close()  # emulate restart before Influx write
    second = {
        **first,
        "message_id": first["message_id"].upper(),
        "gateway_id": "different",
    }
    inbox = Inbox(path)
    assert not inbox.accept(second)
    assert inbox.pending() == row
    inbox.delivered(*row[:2])
    inbox.close()
    inbox = Inbox(path)
    assert not inbox.accept(second)
    assert inbox.pending() is None
    inbox.close()


def test_source_time_identity_and_type_normalization():
    first = validate(encoded(telemetry("node_01", "2026-11-14T10:00:00.123456789123Z")))
    second = validate(encoded(telemetry("node_01", first["timestamp"])))
    assert event_ns(first["timestamp"]) == 1794650400123456789
    assert line_protocol(first) != line_protocol(second)
    assert line_protocol(first).endswith(" 1794650400123456789")
    obj = validate(encoded(telemetry("node_02")))
    obj["measurements"]["aqi"] = Decimal("2.0")
    assert "aqi=2i" in line_protocol(obj)


def test_arbitrary_gateway_string_and_missing_measurements():
    obj = telemetry("node_01")
    obj["gateway_id"] = '\n "\\,= unicode \u2603'
    obj["measurements"] = {"temperature_c": 20}
    line = line_protocol(validate(encoded(obj)))
    assert "\n" not in line
    assert "humidity_pct=" not in line
    assert "temperature_c=20.0" in line


def test_ready_waits_for_successful_qos1_suback():
    consumer = Consumer.__new__(Consumer)
    import threading

    consumer.ready = threading.Event()
    consumer.subscription = None
    connection = Mock()
    connection.subscribe.return_value = (0, 42)
    consumer.on_connect(connection, None, None, SimpleNamespace(is_failure=False), None)
    assert not consumer.ready.is_set()
    consumer.on_subscribe(connection, None, 41, [SimpleNamespace(value=1)], None)
    assert not consumer.ready.is_set()
    consumer.on_subscribe(connection, None, 42, [SimpleNamespace(value=128)], None)
    assert not consumer.ready.is_set()
    consumer.on_subscribe(connection, None, 42, [SimpleNamespace(value=1)], None)
    assert consumer.ready.is_set()


def test_ack_follows_durable_commit_and_storage_failure_is_not_acked(tmp_path):
    import threading

    consumer = Consumer.__new__(Consumer)
    consumer.path = tmp_path / "inbox.sqlite3"
    consumer.stop = threading.Event()
    consumer.storage_failed = threading.Event()
    obj = telemetry("node_01")
    message = SimpleNamespace(
        topic="gateway/forward", retain=False, qos=1, mid=7, payload=encoded(obj)
    )
    connection = Mock()

    def verify_durable(mid, qos):
        inbox = Inbox(consumer.path)
        assert inbox.pending()[1] == obj["message_id"]
        inbox.close()

    connection.ack.side_effect = verify_durable
    consumer.on_message(connection, None, message)
    connection.ack.assert_called_once_with(7, 1)
    connection.reset_mock()
    consumer.path = tmp_path / "nonexistent" / "inbox.sqlite3"
    consumer.on_message(connection, None, message)
    connection.ack.assert_not_called()
    assert consumer.storage_failed.is_set() and consumer.stop.is_set()
