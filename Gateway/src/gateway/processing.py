"""Single-owner validation and durable acceptance; delivery is retryable."""
import sqlite3
import time
from collections import Counter

from .adaptive import Adaptive, PRESSURE
from .eventlog import EventLog
from .delivery import PacedDelivery
from .outbox import Outbox, OutboxFull
from .source_validation import Bucket, SourceValidation, telemetry_validator, timestamp_checker, utc
from .telemetry import dumps_forwarded
from .trace import digest

class Processor(PacedDelivery):
    def __init__(self, config, forward, clock=time.monotonic, wall=time.time, *, auto_forward=True):
        self.c, self.forward, self.clock, self.wall = config, forward, clock, wall
        self.source = SourceValidation(config, clock, wall, lambda: utc())
        self.buckets = self.source.buckets
        settings = config.get("adaptive", {})
        self.adaptive = (Adaptive(settings, config["rate_limit"]["tokens_per_second"], clock)
                         if settings.get("enabled", False) else None)
        self.outbox = self.replay = Outbox(config["replay"]["sqlite_path"], config["replay"]["cache_ttl_seconds"],
                                           config["outbox"], config["storage"]["database_max_bytes"])
        self.auto_forward = auto_forward
        self.retry_at = self.next_send = 0.0
        self.was_connected = False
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

    def process(self, topic, payload, qos=1, retain=False, *, mark=None, occurrence=None):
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
            if mark:
                mark("application_decision", reason=reason, application_id=mid)
            return reason

        if mark:
            mark("validation_start")
        reason, device, mid, now, forwarded = self.source.decide(topic, payload, qos, retain, mark)
        if mark:
            mark("validation_end", reason=reason, application_id=mid)
        if reason != "ACCEPTED":
            if reason == "RATE_LIMIT_EXCEEDED" and self.adaptive is not None and self.adaptive.state == PRESSURE:
                self.adaptive.rate_limit_rejected_in_pressure += 1
            return result(reason)
        if mark:
            mark("outbox_commit_start", application_id=mid)
        try:
            args = (device, mid, now, self.c["server_mqtt"]["topic"], forwarded)
            accepted = self.outbox.accept(*args, occurrence=occurrence) if occurrence else self.outbox.accept(*args)
        except OutboxFull:
            return result("OUTBOX_FULL")
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_FULL:
                return result("OUTBOX_FULL")
            raise
        if not accepted:
            return result("REPLAY_DETECTED")
        if mark:
            mark("outbox_commit", application_id=mid, uplink_digest=digest(dumps_forwarded(forwarded)))
        self.counts["accepted"] += 1
        result("ACCEPTED", "accepted")
        if self.auto_forward:
            return self.drain(limit=1, paced=False) or "ACCEPTED"
        return "ACCEPTED"

    def close(self):
        self.replay.close()
        self.log.close()
