"""Bound callback admission before the single worker; no payloads in drop records."""
import queue
import threading
from collections import Counter
from typing import NamedTuple

class Occupancy(NamedTuple):
    queued_messages: int
    queued_bytes: int
    max_queue_messages: int
    max_queue_bytes: int

class Ingress:
    def __init__(self, max_payload, max_bytes, max_messages=1000):
        self.max_payload, self.max_bytes = max_payload, max_bytes
        self.messages = queue.Queue(maxsize=max_messages)
        self.lock = threading.Lock()
        self.bytes = self.peak_bytes = 0
        self.drops = Counter()
        self.pending = Counter()

    def put(self, message, arrival=None):
        size = len(message.payload) + len(message.topic.encode('utf-8')) + 256
        with self.lock:
            reason = None
            if len(message.payload) > self.max_payload:
                reason = 'PAYLOAD_TOO_LARGE'
            elif self.bytes + size > self.max_bytes or self.messages.full():
                reason = 'INGRESS_QUEUE_FULL'
            if reason:
                self.drops[reason] += 1
                self.pending[reason] += 1
                return False
            self.messages.put_nowait((message.topic, message.payload,
                                      getattr(message, "qos", None), getattr(message, "retain", True), size, arrival))
            self.bytes += size
            self.peak_bytes = max(self.peak_bytes, self.bytes)
            return True

    def get(self, timeout=.25, *, with_arrival=False):
        topic, payload, qos, retain, size, arrival = self.messages.get(timeout=timeout)
        with self.lock:
            self.bytes -= size
        delivery = (topic, payload, qos, retain)
        return (*delivery, arrival) if with_arrival else delivery

    def rejected(self):
        with self.lock:
            result = dict(self.pending)
            self.pending.clear()
            return result

    def occupancy(self):
        """Read both dimensions together on the main worker."""
        with self.lock:
            return Occupancy(self.messages.qsize(), self.bytes, self.messages.maxsize, self.max_bytes)

    def summary(self):
        with self.lock:
            return dict(queued_bytes=self.bytes, peak_queued_bytes=self.peak_bytes,
                        max_bytes=self.max_bytes, drops_by_reason=dict(self.drops))
