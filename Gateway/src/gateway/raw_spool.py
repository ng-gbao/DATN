"""Single-owner experimental FIFO. Values are exact binary uplink frames."""
import fcntl
import sqlite3
from pathlib import Path

from .outbox import OutboxFull, check_write_budget


class RawSpool:
    def __init__(self, path, settings, database_max_bytes):
        self.path, self.settings = Path(path), settings
        self.owner = self.path.with_suffix(".lock").open("a")
        try:
            fcntl.flock(self.owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.db = sqlite3.connect(self.path, timeout=1)
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA wal_autocheckpoint=128")
            self.db.execute("PRAGMA journal_size_limit=524288")
            self.db.execute("PRAGMA cache_size=-1024")
            page_size = self.db.execute("PRAGMA page_size").fetchone()[0]
            limit = self.db.execute(f"PRAGMA max_page_count={database_max_bytes // page_size}").fetchone()[0]
            if limit * page_size > database_max_bytes:
                raise OutboxFull("spool database limit")
            self.db.execute("""CREATE TABLE IF NOT EXISTS raw_spool (
                occurrence TEXT UNIQUE NOT NULL, topic TEXT NOT NULL, frame BLOB NOT NULL,
                bytes INTEGER NOT NULL, failures INTEGER NOT NULL DEFAULT 0,
                next_attempt REAL NOT NULL DEFAULT 0)""")
            self.pending, self.payload_bytes = self.db.execute(
                "SELECT count(*),coalesce(sum(bytes),0) FROM raw_spool").fetchone()
        except BaseException:
            self.close()
            raise

    def accept(self, occurrence, topic, frame):
        size = len(frame)
        check_write_budget(self.db, self.path, self.settings, size)
        if (self.pending >= self.settings["max_pending_messages"]
                or self.payload_bytes + size > self.settings["max_pending_bytes"]):
            raise OutboxFull("raw pending capacity")
        try:
            with self.db:
                self.db.execute("INSERT INTO raw_spool(occurrence,topic,frame,bytes) VALUES(?,?,?,?)",
                                (occurrence, topic, frame, size))
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_FULL:
                raise OutboxFull("raw database capacity") from exc
            raise
        self.pending += 1
        self.payload_bytes += size

    def head(self):
        return self.db.execute("""SELECT NULL,occurrence,topic,frame,bytes,failures,next_attempt
                                  FROM raw_spool ORDER BY rowid LIMIT 1""").fetchone()

    def acknowledge(self, row, now):
        check_write_budget(self.db, self.path, self.settings, row[4])
        with self.db:
            self.db.execute("DELETE FROM raw_spool WHERE occurrence=?", (row[1],))
        self.pending -= 1
        self.payload_bytes -= row[4]

    def failed(self, row, next_attempt):
        check_write_budget(self.db, self.path, self.settings, row[4])
        with self.db:
            self.db.execute("UPDATE raw_spool SET failures=failures+1,next_attempt=? WHERE occurrence=?",
                            (next_attempt, row[1]))

    def summary(self):
        wal = Path(str(self.path) + "-wal")
        return dict(pending=self.pending, pending_payload_bytes=self.payload_bytes,
                    database_bytes=self.path.stat().st_size, wal_bytes=wal.stat().st_size if wal.exists() else 0)

    def close(self):
        try:
            if hasattr(self, "db"):
                self.db.close()
        finally:
            self.owner.close()
