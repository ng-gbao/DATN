"""The forwarded contract in SERVER_INTERFACE.md, with no receipt-time freshness rule."""

import json
import re
from datetime import datetime
from decimal import Decimal, DecimalException
from uuid import UUID, RFC_4122

FIELDS = {
    "gateway_id",
    "device_id",
    "message_id",
    "timestamp",
    "processed_at",
    "measurements",
}
RULES = {
    "node_01": {
        "temperature_c": (-40, 85),
        "humidity_pct": (0, 100),
        "pressure_hpa": (300, 1100),
    },
    "node_02": {"aqi": (1, 5), "tvoc_ppb": (0, 65000), "eco2_ppm": (400, 65000)},
}
UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z")
PROCESSED = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z"
)
UUID4 = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}"
)


class InvalidMessage(ValueError):
    pass


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidMessage("duplicate JSON key")
        result[key] = value
    return result


def _constant(value):
    raise InvalidMessage("nonfinite JSON number")


def timestamp(value, pattern=UTC):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise InvalidMessage("invalid UTC timestamp format")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InvalidMessage("invalid calendar timestamp") from exc


def validate(raw: bytes) -> dict:
    try:
        obj = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_object,
            parse_float=Decimal,
            parse_int=Decimal,
            parse_constant=_constant,
        )
    except (ValueError, UnicodeError, RecursionError, DecimalException) as exc:
        raise InvalidMessage("invalid JSON") from exc
    if not isinstance(obj, dict) or set(obj) != FIELDS:
        raise InvalidMessage("expected exact six-field object")
    if not isinstance(obj["gateway_id"], str):
        raise InvalidMessage("gateway_id must be a string")
    device = obj["device_id"]
    if (
        not isinstance(device, str)
        or not re.fullmatch(r"node_[0-9]{2}", device)
        or device not in RULES
    ):
        raise InvalidMessage("unknown device_id")
    mid = obj["message_id"]
    if not isinstance(mid, str) or not UUID4.fullmatch(mid):
        raise InvalidMessage("message_id must be a hyphenated RFC4122 UUIDv4")
    uid = UUID(mid)
    if uid.version != 4 or uid.variant != RFC_4122:
        raise InvalidMessage("invalid UUIDv4 variant")
    timestamp(obj["timestamp"])
    timestamp(obj["processed_at"], PROCESSED)
    readings = obj["measurements"]
    if (
        not isinstance(readings, dict)
        or not readings
        or not set(readings) <= RULES[device].keys()
    ):
        raise InvalidMessage("invalid measurement fields")
    for key, value in readings.items():
        low, high = RULES[device][key]
        if (
            not isinstance(value, Decimal)
            or not value.is_finite()
            or not low <= value <= high
        ):
            raise InvalidMessage("invalid measurement value")
        if device == "node_02" and value != value.to_integral_value():
            raise InvalidMessage("measurement requires an integer-valued number")
    return obj
