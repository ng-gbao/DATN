"""Isolated raw admission. A committed occurrence is never decided twice."""
import logging
import os
import re
import signal
from functools import partial

from gateway.config import load
from gateway.outbox import check_write_budget
from gateway.raw_envelope import RAW_TOPIC, decode
from gateway.source_validation import SourceValidation
from gateway.telemetry import dumps_forwarded
from gateway.trace import Trace, digest

from .consumer import Consumer
from .storage import Inbox
from .validation import validate

LOG = logging.getLogger("raw_consumer")


class Collision(ValueError):
    """An occurrence identity was reused for a different frame."""


class Admission:
    def __init__(self, config, run, *, clock=None, wall=None, row_limit=50000, byte_limit=8 << 20):
        clocks = {k: v for k, v in dict(clock=clock, wall=wall).items() if v is not None}
        self.source = SourceValidation(config, **clocks)
        self.run, self.gateway = run, config["gateway"]["id"]
        self.config = config
        self.row_limit, self.byte_limit = row_limit, byte_limit
        self.path = config["replay"]["sqlite_path"]
        with self.open() as inbox:
            inbox.db.executescript("""
                CREATE TABLE IF NOT EXISTS raw_occurrence (
                    id TEXT PRIMARY KEY, digest TEXT NOT NULL, reason TEXT NOT NULL,
                    application_id TEXT, sink_inserted INTEGER NOT NULL, charge INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS raw_replay (
                    device TEXT, id TEXT, expires REAL, PRIMARY KEY(device,id));
                CREATE INDEX IF NOT EXISTS raw_replay_expiry ON raw_replay(expires);
            """)

    def open(self):
        from contextlib import closing
        return closing(Inbox(self.path))

    def accept(self, frame, mark=None):
        arrival, payload = decode(frame, self.run, self.gateway)
        checksum = digest(frame)
        if mark:
            mark = partial(mark, occurrence_id=arrival.occurrence, uplink_digest=checksum)
            mark("raw_server_receive", raw_digest=digest(payload), bytes=len(frame),
                 arrival_utc_ns=arrival.utc_ns)
        bucket = self.source.buckets.get(arrival.topic.split("/")[1]) if arrival.topic.startswith("node/") else None
        prior = (bucket.tokens, bucket.last) if bucket is not None else None
        with self.open() as inbox:
            db = inbox.db
            try:
                check_write_budget(db, inbox.path, {**self.config["outbox"], "min_free_bytes": 64 << 20}, len(frame))
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    previous = db.execute("""SELECT digest,reason,application_id,sink_inserted
                                             FROM raw_occurrence WHERE id=?""", (arrival.occurrence,)).fetchone()
                    if previous:
                        if previous[0] != checksum:
                            raise Collision("raw occurrence digest mismatch")
                        return arrival.occurrence, previous[1], previous[2], bool(previous[3]), True
                    limit = self.config["storage"]["database_max_bytes"]
                    page = db.execute("PRAGMA page_size").fetchone()[0]
                    if db.execute(f"PRAGMA max_page_count={limit // page}").fetchone()[0]*page > limit:
                        raise OSError("raw inbox database capacity")
                    count, used = db.execute("SELECT count(*),coalesce(sum(charge),0) FROM raw_occurrence").fetchone()
                    charge = 256
                    if count >= self.row_limit or used + charge > self.byte_limit:
                        raise OSError("raw occurrence ledger capacity")
                    if mark:
                        mark("validation_start")
                    reason, device, mid, now, output = self.source.decide(
                        arrival.topic, payload, arrival.qos, arrival.retain, mark)
                    if mark:
                        mark("validation_end", reason=reason, application_id=mid)
                    inserted = False
                    if reason == "ACCEPTED":
                        replay = db.execute("SELECT expires FROM raw_replay WHERE device=? AND id=?",
                                            (device, mid)).fetchone()
                        if replay and replay[0] > now:
                            reason = "REPLAY_DETECTED"
                        else:
                            canonical = validate(dumps_forwarded(output).encode())
                            inserted = inbox.insert(canonical, max_pending=self.config["outbox"]["max_pending_messages"],
                                                    min_free_bytes=64 << 20)
                            db.execute("""DELETE FROM raw_replay WHERE rowid IN (
                                SELECT rowid FROM raw_replay WHERE expires<=? ORDER BY expires LIMIT 32)""", (now,))
                            db.execute("INSERT OR REPLACE INTO raw_replay VALUES(?,?,?)",
                                       (device, mid, now+self.config["replay"]["cache_ttl_seconds"]))
                    if mark:
                        mark("server_commit_start", application_id=mid)
                    db.execute("INSERT INTO raw_occurrence VALUES(?,?,?,?,?,?)",
                               (arrival.occurrence, checksum, reason, mid, inserted, charge))
            except BaseException:
                if bucket is not None:
                    bucket.tokens, bucket.last = prior
                raise
        if mark:
            mark("server_commit", reason=reason, application_id=mid, sink_inserted=inserted)
        return arrival.occurrence, reason, mid, inserted, False


class RawConsumer(Consumer):
    topic = RAW_TOPIC

    def __init__(self, config, run, trace):
        super().__init__(trace=trace)
        self.admission = Admission(config, run)

    def on_message(self, connection, userdata, message):
        try:
            if message.topic != self.topic or message.retain or message.qos != 1:
                raise ValueError("unexpected raw delivery")
            occurrence, reason, mid, inserted, retransmit = self.admission.accept(message.payload, self.trace)
        except ValueError:
            self.rejected += 1
            if self.trace:
                self.trace("raw_transport_rejected", uplink_digest=digest(message.payload))
            connection.ack(message.mid, message.qos)
            return
        except Exception:
            LOG.exception("raw admission failed without ACK")
            self.storage_failed.set()
            self.stop.set()
            return
        if reason != "ACCEPTED" and not retransmit:
            self.rejected += 1
        if self.trace:
            self.trace("server_decision", occurrence_id=occurrence, application_id=mid,
                       reason=reason, sink_inserted=inserted, retransmit=retransmit)
        connection.ack(message.mid, message.qos)
        if self.trace:
            self.trace("server_subscriber_ack", occurrence_id=occurrence, application_id=mid)


def main():
    run = os.environ["M10_RUN"]
    if (not re.fullmatch(r"m10-[a-z0-9-]{1,48}", run)
            or os.environ["STATE_PATH"] != "/state/m10-inbox.sqlite3"
            or os.environ["MQTT_HOST"] != "broker"
            or os.environ["INFLUX_URL"] != "http://influx:8086"):
        raise SystemExit("isolated Compose environment required")
    trace = Trace("/state/server-trace.jsonl", run, "server") if os.environ.get("M10_TRACE") == "1" else None
    mode = os.environ["M10_MODE"]
    if mode not in ("m0", "m1"):
        raise SystemExit("invalid experimental mode")
    config = load("config/m10.toml")
    if config.get("adaptive", {}).get("enabled"):
        raise SystemExit("static mode required")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    consumer = RawConsumer(config, run, trace) if mode == "m0" else Consumer(trace=trace)
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: consumer.stop.set())
    try:
        consumer.run()
    finally:
        if trace:
            trace.close()


if __name__ == "__main__":
    main()
