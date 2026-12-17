"""Opt-in, bounded JSONL trace. Never include payloads or credentials."""
import hashlib
import json
import os
import socket
import threading
import time
from pathlib import Path


def digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


class Trace:
    def __init__(self, path, run, component, *, limit=16 * 1024 * 1024, buffered=2048):
        self.path = Path(path)
        self.file = self.path.open("ab")
        self.size = self.path.stat().st_size
        self.limit = limit
        self.buffered = buffered
        self.buffer = []
        self.dropped = self.errors = 0
        self.lock = threading.Lock()
        self.base = dict(run_id=run, component=component, host=socket.gethostname(), pid=os.getpid(),
                         boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip())

    def __call__(self, event, **fields):
        with self.lock:
            if len(self.buffer) == self.buffered:
                self.dropped += 1
                return
            self.buffer.append(dict(self.base, event=event, utc_ns=time.time_ns(),
                                    monotonic_ns=time.monotonic_ns(), **fields))

    def flush(self):
        with self.lock:
            pending, self.buffer = self.buffer, []
        for entry in pending:
            line = (json.dumps(entry, separators=(",", ":")) + "\n").encode()
            if self.size + len(line) > self.limit:
                self.dropped += 1
                continue
            try:
                self.file.write(line)
                self.size += len(line)
            except OSError:
                self.errors += 1
        try:
            self.file.flush()
        except OSError:
            self.errors += 1

    def close(self):
        self.flush()
        self.file.close()
        self.path.with_suffix(".status.json").write_text(json.dumps(
            dict(dropped=self.dropped, errors=self.errors, bytes=self.size)) + "\n")
