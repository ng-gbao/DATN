"""Durable inbox and deterministic Influx writes bridge the two storage commits."""

import base64
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

from .telemetry import MEASUREMENTS


def _tag(value):
    return (
        value.replace("\\", "\\\\")
        .replace(" ", "\\ ")
        .replace(",", "\\,")
        .replace("=", "\\=")
    )


def _string(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def event_ns(value):
    base, _, fraction = value[:-1].partition(".")
    delta = datetime.fromisoformat(base).replace(tzinfo=timezone.utc) - datetime(
        1970, 1, 1, tzinfo=timezone.utc
    )
    return (delta.days * 86400 + delta.seconds) * 1_000_000_000 + int(
        (fraction + "000000000")[:9]
    )


def line_protocol(obj):
    # Arbitrary gateway strings are encoded reversibly to keep line protocol safe,
    # including newlines and empty strings, without adding Gateway format rules.
    gateway_tag = "b64:" + base64.urlsafe_b64encode(
        obj["gateway_id"].encode("utf-8", "surrogatepass")
    ).decode("ascii")
    tags = f"device_id={obj['device_id']},gateway_id={_tag(gateway_tag)},message_id={obj['message_id'].lower()}"
    values = []
    for key, value in sorted(obj["measurements"].items()):
        encoded = (
            f"{int(value)}i" if MEASUREMENTS[key]["influx_type"] == "integer" else repr(float(value))
        )
        values.append(f"{key}={encoded}")
    for key, value in (
        ("source_message_id", obj["message_id"]),
        ("source_timestamp", obj["timestamp"]),
        ("processed_at", obj["processed_at"]),
    ):
        values.append(f"{key}={_string(value)}")
    return f"telemetry,{tags} {','.join(values)} {event_ns(obj['timestamp'])}"


class Inbox:
    def __init__(self, path):
        self.path = Path(path)
        self.db = sqlite3.connect(path, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS inbox (device TEXT, message TEXT, line TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(device,message))"
        )
        self.db.execute("CREATE INDEX IF NOT EXISTS pending ON inbox(delivered)")
        self.db.commit()

    def accept(self, obj, *, max_pending=10000, min_free_bytes=0):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            return self.insert(obj, max_pending=max_pending, min_free_bytes=min_free_bytes)

    def insert(self, obj, *, max_pending, min_free_bytes):
        """Insert within the caller's open write transaction."""
        key = (obj["device_id"], obj["message_id"].lower())
        if self.db.execute(
            "SELECT 1 FROM inbox WHERE device=? AND message=?", key
        ).fetchone():
            return False
        if (
            self.db.execute(
                "SELECT count(*) FROM inbox WHERE delivered=0"
            ).fetchone()[0]
            >= max_pending
        ):
            raise OSError("durable inbox pending capacity reached")
        if shutil.disk_usage(self.path.parent).free < min_free_bytes:
            raise OSError("durable inbox disk reserve reached")
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO inbox(device,message,line) VALUES (?,?,?)",
            (obj["device_id"], obj["message_id"].lower(), line_protocol(obj)),
        )
        return cursor.rowcount == 1

    def counts(self):
        counts = dict(
            self.db.execute("SELECT delivered,count(*) FROM inbox GROUP BY delivered")
        )
        return {
            "pending": counts.get(0, 0),
            "delivered": counts.get(1, 0),
            "quarantined": counts.get(-1, 0),
        }

    def pending(self):
        return self.db.execute(
            "SELECT device,message,line FROM inbox WHERE delivered=0 ORDER BY rowid LIMIT 1"
        ).fetchone()

    def delivered(self, device, message):
        with self.db:
            self.db.execute(
                "UPDATE inbox SET delivered=1 WHERE device=? AND message=?",
                (device, message),
            )

    def close(self):
        self.db.close()

    def quarantine(self, device, message):
        with self.db:
            self.db.execute(
                "UPDATE inbox SET delivered=-1 WHERE device=? AND message=?",
                (device, message),
            )


class InfluxWriter:
    def __init__(self, url, org, bucket, token):
        self.url = (
            url.rstrip("/")
            + "/api/v2/write?"
            + urlencode({"org": org, "bucket": bucket, "precision": "ns"})
        )
        self.token = token
        # The DB is an internal endpoint; never send telemetry through host proxies.
        self.http = build_opener(ProxyHandler({}))

    def write(self, line):
        request = Request(
            self.url,
            data=line.encode(),
            method="POST",
            headers={
                "Authorization": f"Token {self.token}",
                "Content-Type": "text/plain; charset=utf-8",
            },
        )
        with self.http.open(request, timeout=10) as response:
            if response.status != 204:
                raise OSError(f"unexpected database response: {response.status}")
