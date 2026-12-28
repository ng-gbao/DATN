"""Build temporary M17.2 overlays from the pinned M15 packages, never in a worktree."""
from pathlib import Path
import hashlib
import json
import re


def sha(data):
    return hashlib.sha256(data).hexdigest()


def change(code, old, new):
    if code.count(old) != 1:
        raise ValueError(f"Unexpected M10 source near {old[:40]}")
    return code.replace(old, new)


# Arrival and immutable source plus exactly one admission timestamp. M0 policy
# still stamps processed_at on the server. M1 preserves its Pi decision time.
def controlled(path, text):
    if path == "raw_forward.py":
        return change(text, "frame = encode(arrival, payload)",
                      "frame = utc().encode() + encode(arrival, payload)")
    if path == "__main__.py":
        return change(text, "processor.process(topic, payload, qos, retain, mark=mark,",
                      "processor.arrival = arrival\n                    processor.process(topic, payload, qos, retain, mark=mark,")
    if path == "processing.py":
        text = "from .raw_envelope import encode\n" + text
        text = change(text, 'args = (device, mid, now, self.c["server_mqtt"]["topic"], forwarded)',
                      '''frame = forwarded["processed_at"].encode() + encode(self.arrival, payload)
            args = (device, mid, now, self.c["server_mqtt"]["topic"], frame)''')
        return change(text, "digest(dumps_forwarded(forwarded))", "digest(frame)")
    if path == "outbox.py":
        return change(text, """payload = dumps_forwarded(forwarded)
        size = len(payload.encode('utf-8'))""", """payload = forwarded
        size = len(payload)""")
    if path == "raw_consumer.py":
        text = change(text, "decode(frame, self.run, self.gateway)",
                      "decode(frame[24:], self.run, self.gateway)")
        return change(text, "else Consumer(trace=trace)", """else Consumer(trace=trace)
    if mode == 'm1':
        consumer.topic = RAW_TOPIC
        consumer.control_identity = (run, config['gateway']['id'])""")
    if path == "consumer.py":
        return change(text, "obj = validate(message.payload)", """from gateway.raw_envelope import decode
            from gateway.telemetry import dumps_forwarded
            from decimal import Decimal
            arrival, source = decode(message.payload[24:], *self.control_identity)
            accepted = json.loads(source, parse_float=Decimal)
            accepted.update(gateway_id=arrival.gateway, processed_at=message.payload[:24].decode())
            obj = validate(dumps_forwarded(accepted).encode())""")
    return text


def timed(name, text):
    """Record numbers in memory, serialize only after the operation."""
    if name == "mqtt.py":
        text = "import time\n" + text
        text = change(text, "self.active = None\n        self.connection =",
                      """self.active = None
        self.acks = {}
        self.connection =""")
        text = change(text, 'self.connection.start(config["connect_timeout_seconds"])',
                      '''self.connection.client.on_publish = self.observe_puback
        self.connection.start(config["connect_timeout_seconds"])

    def observe_puback(self, client, userdata, mid, reason, properties):
        self.acks[mid] = time.monotonic_ns()''')
        text = change(text, "key = (topic, payload)", """self.observation = {}
        key = (topic, payload)""")
        text = change(text, "old_key, info = self.active", """self.observation["old_wait_ns"] = time.monotonic_ns()
            old_key, info = self.active""")
        text = change(text, "info = self.connection.client.publish(topic, payload, qos=1, retain=False)",
                      """self.observation["publish_ns"] = time.monotonic_ns()
            info = self.connection.client.publish(topic, payload, qos=1, retain=False)
            self.observation["returned_ns"] = time.monotonic_ns()""")
        return change(text, "if info.is_published():", """self.observation["mid"] = info.mid
        if info.is_published():""")
    if name != "delivery.py":
        return text
    text = "import time\n" + text
    text = change(text, "start = self.clock()", """prior_due = self.next_send
            pending_at_start = self.outbox.pending
            self.forward.observation = {}
            start = self.clock()""")
    text = change(text, 'trace("forward_attempt", **fields)',
                  '''trace("forward_attempt", prior_due_ns=round(prior_due*1e9),
                      depth=pending_at_start, retry_index=row[5], dispatch_ns=round(start*1e9), **fields)''')
    text = change(text, 'self.outbox.acknowledge(row, self.wall())',
                  '''cleanup_ns = time.monotonic_ns()
                    self.outbox.acknowledge(row, self.wall())''')
    text = change(text, 'trace("forward_cleanup_commit", **fields)',
                  '''trace("forward_cleanup_commit", cleanup_ns=cleanup_ns,
                              depth_after=self.outbox.pending, **fields)''')
    return change(text, 'self.log.event(', '''if trace:
                data = self.forward.observation
                trace("transport_observation", **data, **fields, result=reason,
                      puback_ns=self.forward.acks.pop(data.get("mid"), None),
                      next_due_ns=round(self.next_send*1e9))
            self.log.event(''')
