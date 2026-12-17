"""Single-owner SQLite replay + outbox; presence means delivery is still owed.

No persisted IN_FLIGHT flag is needed: every retained row is retried after restart.
Only a confirmed broker PUBACK permits deletion. Never run two owners of a file.
"""
import fcntl
import shutil
import sqlite3
from pathlib import Path

from .telemetry import dumps_forwarded


class OutboxFull(Exception):
    """Explicit refusal before durable acceptance; no replay claim is committed."""


def check_write_budget(db, path, settings, payload_bytes=0):
    # journal_size_limit alone does not cap a WAL pinned by an external reader.
    # Reserve 1 MiB for one bounded mutation. Refuse writes if checkpointing
    # cannot release the WAL; retained rows remain recoverable.
    reserve = 1048576 + 2 * payload_bytes
    if reserve > settings['wal_max_bytes']:
        raise OutboxFull('Single mutation exceeds WAL reserve')
    wal = Path(str(path) + '-wal')
    if wal.exists() and wal.stat().st_size + reserve > settings['wal_max_bytes']:
        busy, _, _ = db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
        if busy:
            raise OutboxFull('WAL pinned by reader')
    if shutil.disk_usage(path.parent).free < settings['min_free_bytes']:
        raise OutboxFull('Disk reserve reached')


class Outbox:
    def __init__(self, path, ttl, settings, database_max_bytes=67108864):
        self.path, self.ttl, self.settings = Path(path), ttl, settings
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.owner = open(str(self.path) + '.lock', 'a')
        try:
            fcntl.flock(self.owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.owner.close()
            raise RuntimeError('Replay/outbox already has an active owner') from None
        try:
            self.db = sqlite3.connect(path, timeout=1)
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('PRAGMA wal_autocheckpoint=128')
            self.db.execute('PRAGMA journal_size_limit=524288')
            self.db.execute('PRAGMA cache_size=-1024')
            page_size = self.db.execute('PRAGMA page_size').fetchone()[0]
            actual_limit = self.db.execute(f'PRAGMA max_page_count={database_max_bytes // page_size}').fetchone()[0]
            if actual_limit * page_size > database_max_bytes:
                raise OSError('Existing database exceeds configured page budget; preserve it and raise the budget')
            # Additive, transactional migration. Existing replay values stay intact.
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                self.db.execute('CREATE TABLE IF NOT EXISTS replay (device TEXT, id TEXT, expires REAL, PRIMARY KEY(device,id))')
                self.db.execute('CREATE INDEX IF NOT EXISTS replay_expiry ON replay(expires)')
                self.db.execute('CREATE INDEX IF NOT EXISTS replay_case ON replay(device,id COLLATE NOCASE)')
                self.db.execute('''CREATE TABLE IF NOT EXISTS outbox (
                    device TEXT NOT NULL, id TEXT NOT NULL, topic TEXT NOT NULL,
                    payload TEXT NOT NULL, payload_bytes INTEGER NOT NULL,
                    accepted_at REAL NOT NULL, failures INTEGER NOT NULL DEFAULT 0,
                    next_attempt REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY(device,id))''')
            self.pending, self.payload_bytes = self.db.execute(
                'SELECT count(*),coalesce(sum(payload_bytes),0) FROM outbox').fetchone()
        except BaseException:
            if hasattr(self, 'db'):
                self.db.close()
            self.owner.close()
            raise

    def _write_budget(self, payload_bytes=0):
        check_write_budget(self.db, self.path, self.settings, payload_bytes)

    def enable_occurrence_trace(self):
        self.db.execute("""CREATE TABLE IF NOT EXISTS m10_outbox_trace (
            device TEXT, id TEXT, occurrence TEXT NOT NULL, PRIMARY KEY(device,id))""")
        self.trace_enabled = True

    def trace_occurrence(self, row):
        if getattr(self, "trace_enabled", False):
            hit = self.db.execute("SELECT occurrence FROM m10_outbox_trace WHERE device=? AND id=?",
                                  row[:2]).fetchone()
            return hit[0] if hit else None
        return None

    def accept(self, device, mid, now, topic, forwarded, *, occurrence=None):
        payload = dumps_forwarded(forwarded)
        size = len(payload.encode('utf-8'))
        self._write_budget(size)
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            # Pending rows protect their IDs even after normal replay TTL expiry.
            if self.db.execute('SELECT 1 FROM outbox WHERE device=? AND id=?', (device, mid)).fetchone():
                return False
            if self.db.execute('SELECT 1 FROM replay WHERE device=? AND id=? COLLATE NOCASE AND expires>?',
                               (device, mid, now)).fetchone():
                return False
            if self.pending >= self.settings['max_pending_messages'] or self.payload_bytes + size > self.settings['max_pending_bytes']:
                raise OutboxFull('Pending capacity reached')
            # Bounded expiry maintenance, including old mixed-case keys. Never
            # remove the replay claim associated with an undelivered row.
            self.db.execute('''DELETE FROM replay WHERE rowid IN (
                SELECT r.rowid FROM replay r WHERE expires<=? AND NOT EXISTS (
                    SELECT 1 FROM outbox o WHERE o.device=r.device AND o.id=r.id COLLATE NOCASE)
                ORDER BY expires LIMIT 32)''', (now,))
            self.db.execute('INSERT INTO replay VALUES(?,?,?) ON CONFLICT(device,id) DO UPDATE SET expires=excluded.expires',
                            (device, mid, now + self.ttl))
            self.db.execute('INSERT INTO outbox(device,id,topic,payload,payload_bytes,accepted_at) VALUES(?,?,?,?,?,?)',
                            (device, mid, topic, payload, size, now))
            if occurrence is not None:
                self.db.execute("INSERT INTO m10_outbox_trace VALUES(?,?,?)", (device, mid, occurrence))
        self.pending += 1
        self.payload_bytes += size
        return True

    def head(self):
        return self.db.execute('''SELECT device,id,topic,payload,payload_bytes,failures,next_attempt
                                  FROM outbox ORDER BY rowid LIMIT 1''').fetchone()

    def acknowledge(self, row, now):
        self._write_budget(row[4])
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            # Normally retain the original claim unchanged, saving replay/index
            # writes. Refresh an expired claim after a long offline delivery.
            self.db.execute('UPDATE replay SET expires=? WHERE device=? AND id=? COLLATE NOCASE AND expires<=?',
                            (now + self.ttl, row[0], row[1], now))
            self.db.execute('DELETE FROM outbox WHERE device=? AND id=?', row[:2])
            if getattr(self, "trace_enabled", False):
                self.db.execute('DELETE FROM m10_outbox_trace WHERE device=? AND id=?', row[:2])
        self.pending -= 1
        self.payload_bytes -= row[4]

    def failed(self, row, next_attempt):
        self._write_budget(row[4])
        with self.db:
            self.db.execute('UPDATE outbox SET failures=failures+1,next_attempt=? WHERE device=? AND id=?',
                            (next_attempt, row[0], row[1]))

    def summary(self):
        return dict(pending=self.pending, pending_payload_bytes=self.payload_bytes,
                    database_bytes=self.path.stat().st_size,
                    wal_bytes=self._size('-wal'), shm_bytes=self._size('-shm'))

    def _size(self, suffix):
        path = Path(str(self.path) + suffix)
        return path.stat().st_size if path.exists() else 0

    def close(self):
        try:
            self.db.close()
        finally:
            self.owner.close()
