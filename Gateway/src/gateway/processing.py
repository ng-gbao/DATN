"""Single-owner validation and durable acceptance; delivery is retryable."""
import json
import re
import sqlite3
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, DecimalException
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, validators
from .adaptive import Adaptive, PRESSURE
from .eventlog import EventLog
from .outbox import Outbox, OutboxFull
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

class Processor:
    def __init__(self, config, forward, clock=time.monotonic, wall=time.time, *, auto_forward=True):
        self.c, self.forward, self.clock, self.wall = config, forward, clock, wall
        self.buckets = {d: Bucket(config["rate_limit"]["tokens_per_second"],
                                 config["rate_limit"]["burst_capacity"], clock) for d in config["devices"]}
        settings = config.get("adaptive", {})
        self.adaptive = (Adaptive(settings, config["rate_limit"]["tokens_per_second"], clock)
                         if settings.get("enabled", False) else None)
        self.outbox = self.replay = Outbox(config["replay"]["sqlite_path"], config["replay"]["cache_ttl_seconds"],
                                           config["outbox"], config["storage"]["database_max_bytes"])
        self.auto_forward = auto_forward
        self.retry_at = self.next_send = 0.0
        self.was_connected = False
        self.validator = telemetry_validator(json.loads(Path(config["validation"]["schema_path"]).read_text(), parse_float=Decimal))
        self.counts = Counter(received=0, accepted=0, forwarded_confirmed=0, forward_failed=0, retry_attempts=0, delivery_attempts=0,
                              recovered_pending=self.outbox.pending)
        self.rejected = Counter()
        self.latencies = []
        self.log = EventLog(config["logging"], clock)

    def summary(self, *, include_adaptive_timing=True):
        n = self.counts["received"]
        owed = self.counts["accepted"] + self.counts["recovered_pending"]
        snapshot = {**self.counts, "outbox": self.outbox.summary(), "rejected_by_reason": dict(self.rejected),
                    "reject_ratio": sum(self.rejected.values()) / n if n else 0,
                    "forward_ratio": self.counts["forwarded_confirmed"] / owed if owed else 0}
        if self.adaptive is not None:
            snapshot["adaptive"] = self.adaptive.summary(include_timing=include_adaptive_timing)
        return snapshot

    def sample_ingress(self, read_occupancy):
        adaptive = self.adaptive
        previous = adaptive.sample_if_due(read_occupancy)
        if previous is not None:
            for bucket in self.buckets.values():
                bucket.set_rate(adaptive.rate, adaptive.observed_at)
            self.log.event(dict(timestamp=utc(), outcome="adaptive_transition",
                                reason_code=("INGRESS_PRESSURE_CONFIRMED" if adaptive.state == PRESSURE
                                             else "INGRESS_RECOVERY_CONFIRMED"),
                                previous_state=previous, **adaptive.summary(include_timing=False)))

    def reject_ingress(self, reason, count):
        self.counts["received"] += count
        self.rejected[reason] += count
        self.log.event(dict(timestamp=utc(), device_id=None, message_id=None,
                                       outcome="rejected", reason_code=reason, count=count,
                                       latency_ms=0))

    def process(self, topic, payload, qos=1, retain=False):
        start = self.clock()
        self.counts["received"] += 1
        device = mid = None
        def result(reason, outcome="rejected"):
            latency = (self.clock() - start) * 1000
            self.latencies.append(latency)
            # Bound in-memory diagnostics; full durations remain in JSONL.
            if len(self.latencies) > 10000:
                del self.latencies[:5000]
            if outcome == "rejected":
                self.rejected[reason] += 1
            self.log.event(dict(timestamp=utc(), device_id=device[:128] if device else None, message_id=mid,
                                outcome=outcome, reason_code=reason, latency_ms=latency))
            return reason

        match = re.fullmatch(r"node/([^/]+)/data", topic)
        if not match:
            return result("INVALID_TOPIC")
        device = match[1]
        if device not in self.buckets:
            return result("UNKNOWN_DEVICE")
        if not self.buckets[device].take():
            if self.adaptive is not None and self.adaptive.state == PRESSURE:
                self.adaptive.rate_limit_rejected_in_pressure += 1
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
        forwarded = dict(data, gateway_id=self.c["gateway"]["id"], processed_at=utc())
        try:
            accepted = self.outbox.accept(device, mid, now, self.c["server_mqtt"]["topic"], forwarded)
        except OutboxFull:
            return result("OUTBOX_FULL")
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_FULL:
                return result("OUTBOX_FULL")
            raise
        if not accepted:
            return result("REPLAY_DETECTED")
        self.counts["accepted"] += 1
        result("ACCEPTED", "accepted")
        if self.auto_forward:
            return self.drain(limit=1, paced=False) or "ACCEPTED"
        return "ACCEPTED"

    def wait_timeout(self, maximum):
        """Sleep until ingress, the next paced send, or a bounded health check."""
        if not self.outbox.pending or not getattr(self.forward, "ready", lambda: True)():
            return maximum
        return min(maximum, max(0.0, max(self.retry_at, self.next_send) - self.clock()))

    def drain(self, limit=None, *, paced=True):
        """One bounded FIFO slice. A timeout retains the head and its exact bytes.

        Runtime uses paced delivery; synchronous callers retain their old API.
        Paho's retained MQTTMessageInfo is reused while an outcome is uncertain.
        """
        connected = getattr(self.forward, "ready", lambda: True)()
        if connected and not self.was_connected:
            self.retry_at = 0.0  # Reconnect retries immediately, without a Node.
        self.was_connected = connected
        if not connected or self.clock() < self.retry_at:
            return None
        reason = None
        for _ in range(limit or self.c["outbox"]["batch_size"]):
            if paced and self.clock() < self.next_send:
                break
            if not self.outbox.pending:
                break
            row = self.outbox.head()
            if row is None:
                break
            self.counts["delivery_attempts"] += 1
            if row[5]:
                self.counts["retry_attempts"] += 1
            start = self.clock()
            try:
                if hasattr(self.forward, "publish_stored"):
                    reason = self.forward.publish_stored(row[2], row[3])
                else:
                    reason = self.forward(json.loads(row[3]))
            except TimeoutError:
                reason = "FORWARD_TIMEOUT"
            except (OSError, RuntimeError, ValueError):
                reason = "FORWARD_FAILED"
            delay = min(self.c["outbox"]["retry_initial_seconds"] * 2 ** min(row[5], 20),
                        self.c["outbox"]["retry_max_seconds"])
            self.next_send = self.clock() + 1 / self.c["outbox"]["max_per_second"]
            try:
                if reason == "FORWARDED_CONFIRMED":
                    self.outbox.acknowledge(row, self.wall())
                    self.counts["forwarded_confirmed"] += 1
                    self.retry_at = 0.0
                else:
                    reason = reason if reason in ("FORWARD_TIMEOUT", "FORWARD_FAILED") else "FORWARD_FAILED"
                    self.outbox.failed(row, self.wall() + delay)
                    self.counts["forward_failed"] += 1
                    self.retry_at = self.clock() + delay
            except OutboxFull:
                # Even a received PUBACK is uncertain locally until cleanup commits.
                # Keep the row; permit another idempotent publish after capacity returns.
                reason = "OUTBOX_STORAGE_PRESSURE"
                self.retry_at = self.clock() + self.c["outbox"]["retry_max_seconds"]
            self.log.event(dict(timestamp=utc(), device_id=row[0], message_id=row[1],
                                outcome="forwarded" if reason == "FORWARDED_CONFIRMED" else "forward_failed",
                                reason_code=reason, latency_ms=(self.clock()-start)*1000))
            if reason != "FORWARDED_CONFIRMED":
                break
        return reason

    def close(self):
        self.replay.close()
        self.log.close()
