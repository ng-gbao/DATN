"""FIFO delivery loop used by both processing placements."""
import json

from .outbox import OutboxFull
from .source_validation import utc
from .trace import digest


class PacedDelivery:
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
        attempt_start_pacing = self.c["outbox"].get("attempt_start_pacing", False)
        interval = 1 / self.c["outbox"]["max_per_second"]
        for _ in range(limit or self.c["outbox"]["batch_size"]):
            if (paced or attempt_start_pacing) and self.clock() < self.next_send:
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
            trace = getattr(self, "trace", None)
            if trace:
                fields = dict(uplink_digest=digest(row[3]), bytes=row[4],
                              application_id=row[1] if row[0] else None,
                              occurrence_id=self.outbox.trace_occurrence(row) if row[0] else row[1])
                trace("forward_attempt", **fields)

            # M2 advances the deadline only when Paho is about to start a new
            # publish. Waiting again on an uncertain message leaves it intact.
            attempt_started = None

            def on_publish_start():
                nonlocal attempt_started
                attempt_started = self.clock()
                self.next_send = attempt_started + interval

            try:
                if attempt_start_pacing:
                    reason = self.forward.publish_stored(row[2], row[3], on_publish_start=on_publish_start)
                elif hasattr(self.forward, "publish_stored"):
                    reason = self.forward.publish_stored(row[2], row[3])
                else:
                    reason = self.forward(json.loads(row[3]))
            except TimeoutError:
                reason = "FORWARD_TIMEOUT"
            except (OSError, RuntimeError, ValueError):
                reason = "FORWARD_FAILED"
            if trace:
                if attempt_started is not None:
                    trace("publish_start", attempt_start_monotonic_ns=round(attempt_started * 1e9), **fields)
                trace("uplink_result", reason=reason, **fields)
            delay = min(self.c["outbox"]["retry_initial_seconds"] * 2 ** min(row[5], 20),
                        self.c["outbox"]["retry_max_seconds"])
            if not attempt_start_pacing:
                self.next_send = self.clock() + interval
            try:
                if reason == "FORWARDED_CONFIRMED":
                    self.outbox.acknowledge(row, self.wall())
                    if trace:
                        trace("forward_cleanup_commit", **fields)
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
