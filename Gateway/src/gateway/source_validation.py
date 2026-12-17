"""Ordered source application decisions shared by the edge and centralized paths."""
import json
import re
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal, DecimalException
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, validators

from .telemetry import MEASUREMENTS, valid_diagnostics, valid_number

def timestamp_checker():
    checker = FormatChecker()
    @checker.checks("date-time", raises=(ValueError, OverflowError))
    def strict_utc(value):
        if not isinstance(value, str):
            return True  # Schema type handles non-strings.
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z", value):
            return False
        datetime.fromisoformat(value[:-1] + "+00:00")
        return True
    return checker

def utc():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def telemetry_validator(schema):
    # JSON Schema integer means an integral number, including Decimal("2.0").
    # Parse the schema with Decimal too so its exclusive decimal limits are exact.
    integer = lambda checker, value: (
        not isinstance(value, bool) and isinstance(value, (int, float, Decimal))
        and Decimal(str(value)).is_finite()
        and Decimal(str(value)) == Decimal(str(value)).to_integral_value()
    )
    types = Draft202012Validator.TYPE_CHECKER.redefine("integer", integer)
    validator = validators.extend(Draft202012Validator, type_checker=types)
    return validator(schema, format_checker=timestamp_checker())

class Bucket:
    def __init__(self, rate, burst, clock=time.monotonic):
        self.rate, self.burst, self.clock = rate, burst, clock
        self.tokens, self.last = float(burst), clock()

    def refill(self, now):
        self.tokens = min(self.burst, self.tokens + max(0, now - self.last) * self.rate)
        self.last = now

    def set_rate(self, rate, now):
        self.refill(now)
        self.rate = rate

    def take(self):
        self.refill(self.clock())
        if self.tokens < 1:
            return False
        self.tokens -= 1
        return True

class SourceValidation:
    def __init__(self, config, clock=time.monotonic, wall=time.time, output_clock=utc):
        self.c, self.wall, self.output_clock = config, wall, output_clock
        self.buckets = {d: Bucket(config["rate_limit"]["tokens_per_second"],
                                 config["rate_limit"]["burst_capacity"], clock) for d in config["devices"]}
        schema = Path(config["validation"]["schema_path"]).read_text()
        self.validator = telemetry_validator(json.loads(schema, parse_float=Decimal))

    def decide(self, topic, payload, qos, retain, mark=None):
        device = mid = None
        def result(reason):
            return reason, device, mid, None, None

        match = re.fullmatch(r"node/([^/]+)/data", topic)
        if not match:
            return result("INVALID_TOPIC")
        device = match[1]
        if device not in self.buckets:
            return result("UNKNOWN_DEVICE")
        if mark:
            mark("quota_start")
        allowed = self.buckets[device].take()
        if mark:
            mark("quota_end", allowed=allowed)
        if not allowed:
            return result("RATE_LIMIT_EXCEEDED")
        if qos != 1:
            return result("SOURCE_QOS_NOT_SUPPORTED")
        if retain:
            return result("RETAINED_PUBLICATION")
        if len(payload) > self.c["validation"]["max_payload_bytes"]:
            return result("PAYLOAD_TOO_LARGE")
        try:
            def pairs(items):
                out = {}
                for k, v in items:
                    if k in out:
                        raise ValueError("duplicate key")
                    out[k] = v
                return out
            def constant(value):
                raise ValueError("nonfinite")
            text = payload.decode("utf-8")
            data = json.loads(text, parse_constant=constant, object_pairs_hook=pairs,
                              parse_float=Decimal)
        except (ValueError, UnicodeError, RecursionError, DecimalException):
            return result("INVALID_JSON")
        if not self.validator.is_valid(data):
            return result("SCHEMA_INVALID")
        if any(name not in MEASUREMENTS or not valid_number(value, MEASUREMENTS[name])
               for name, value in data["measurements"].items()):
            return result("SCHEMA_INVALID")
        try:
            uid = uuid.UUID(data["message_id"])
            if uid.version != 4 or uid.variant != uuid.RFC_4122 or not data["timestamp"].endswith("Z"):
                return result("SCHEMA_INVALID")
            mid = data["message_id"].lower()
            stamp = datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00")).timestamp()
        except (ValueError, OverflowError):
            return result("SCHEMA_INVALID")
        if data["device_id"] != device:
            return result("DEVICE_ID_MISMATCH")
        if set(data["measurements"]) - set(self.c["devices"][device]["allowed_fields"]):
            return result("SENSOR_FIELDS_NOT_ALLOWED")
        if not valid_diagnostics(data["measurements"]):
            return result("SCHEMA_INVALID")
        now = self.wall()
        if not -self.c["replay"]["max_future_seconds"] <= now - stamp <= self.c["replay"]["max_past_seconds"]:
            return result("TIMESTAMP_OUT_OF_WINDOW")
        forwarded = dict(data, gateway_id=self.c["gateway"]["id"], processed_at=self.output_clock())
        return "ACCEPTED", device, mid, now, forwarded
