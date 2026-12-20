"""Experimental Pi raw transport. The application decision runs on the Server."""
import argparse
import re
import time
from collections import Counter
from pathlib import Path

from .config import load
from .delivery import PacedDelivery
from .eventlog import EventLog
from .outbox import OutboxFull
from .raw_envelope import RAW_TOPIC, encode
from .raw_spool import RawSpool
from .source_validation import utc
from .trace import digest

LOCAL_PORT = 18885
TLS_PORT = 18887


class RawForward(PacedDelivery):
    adaptive = None

    def __init__(self, config, forward, trace=None):
        self.c, self.forward, self.trace = config, forward, trace
        self.clock, self.wall = time.monotonic, time.time
        self.retry_at = self.next_send = 0.0
        self.was_connected = False
        self.outbox = RawSpool(config["replay"]["sqlite_path"], config["outbox"],
                               config["storage"]["database_max_bytes"])
        self.log = EventLog(config["logging"], self.clock)
        self.counts = Counter(recovered_pending=self.outbox.pending)
        self.rejected = Counter()

    def reject_ingress(self, reason, count):
        self.rejected[reason] += count
        self.log.event(dict(timestamp=utc(), reason_code=reason, outcome="rejected", count=count))

    def process(self, arrival, payload, mark):
        try:
            frame = encode(arrival, payload)
        except ValueError:
            self.reject_ingress("RAW_FRAME_LIMIT", 1)
            if mark:
                mark("raw_spool_refused", reason="RAW_FRAME_LIMIT")
            return
        try:
            if mark:
                mark("raw_spool_commit_start")
            self.outbox.accept(arrival.occurrence, RAW_TOPIC, frame)
        except OutboxFull:
            self.reject_ingress("OUTBOX_FULL", 1)
            if mark:
                mark("raw_spool_refused", reason="OUTBOX_FULL")
            return
        self.counts["raw_admitted"] += 1
        if mark:
            mark("raw_spool_commit", raw_bytes=len(payload), envelope_bytes=len(frame)-len(payload),
                 bytes=len(frame), uplink_digest=digest(frame))

    def summary(self, **kwargs):
        return dict(self.counts, rejected_by_reason=dict(self.rejected), outbox=self.outbox.summary())

    def close(self):
        self.outbox.close()


def main():
    from .__main__ import run
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("m0", "m1"))
    parser.add_argument("--run", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    config = load(args.config)
    here = Path.cwd()
    if (not re.fullmatch(r"m10-[a-z0-9-]{1,48}", args.run)
            or not (here / ".m10-experiment").is_file()
            or (here / ".m10-experiment").read_text().strip() != args.run
            or config.get("adaptive", {}).get("enabled")
            or (args.mode == "m0" and config["outbox"].get("attempt_start_pacing", False))
            or (config["local_mqtt"]["host"], config["local_mqtt"]["port"]) != ("127.0.0.1", LOCAL_PORT)
            or config["server_mqtt"]["port"] != TLS_PORT
            or config["server_mqtt"]["topic"] != ("experiment/gw_01/raw" if args.mode == "m0" else "gateway/forward")
            or Path(config["replay"]["sqlite_path"]).resolve().parent != here
            or Path(config["logging"]["log_path"]).resolve().parent != here):
        parser.error("isolated M10 run, listeners and state required")
    run(config, raw=args.mode == "m0", run_id=args.run, trace_path="gateway-trace.jsonl" if args.trace else None)


if __name__ == "__main__":
    main()
