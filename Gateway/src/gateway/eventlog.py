"""Finite JSONL retention; storage errors remain visible to the service manager."""
import json
import logging
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

class StrictRotatingHandler(RotatingFileHandler):
    def handleError(self, record):
        raise  # Never silently swallow a full disk or failed rollover.

class EventLog:
    def __init__(self, config, clock=time.monotonic):
        size = config.get('max_bytes', 4194304)
        backups = config.get('backup_count', 7)
        if type(size) is not int or type(backups) is not int or size < 1024 or backups < 1 or size*(backups+1) > 32*1024*1024:
            raise ValueError('JSONL rotation must fit the 32 MiB budget')
        path = Path(config['log_path'])
        path.parent.mkdir(parents=True, exist_ok=True)
        # Preserve old evidence; do not carry oversized legacy files or a larger
        # old retention policy into a supposedly bounded runtime.
        for old in path.parent.glob(path.name+'*'):
            suffix = old.name[len(path.name):]
            if suffix == '' or (suffix.startswith('.') and suffix[1:].isdigit()):
                if old.stat().st_size > size or (suffix and int(suffix[1:]) > backups):
                    raise ValueError('Archive legacy logs before applying the rotation budget')
        self.handler = StrictRotatingHandler(path, maxBytes=size, backupCount=backups, encoding='utf-8')
        self.clock, self.pending, self.last = clock, {}, clock()

    def write(self, line):
        record = logging.LogRecord('gateway', logging.INFO, '', 0, line.rstrip('\n'), (), None)
        if len((record.msg+'\n').encode('utf-8')) >= self.handler.maxBytes:
            raise ValueError('Log record exceeds rotation size')
        self.handler.handle(record)

    def event(self, event):
        if event['reason_code'] in ('RATE_LIMIT_EXCEEDED', 'INGRESS_QUEUE_FULL', 'OUTBOX_FULL'):
            key = (event['reason_code'], event.get('device_id'))
            if key in self.pending:
                self.pending[key]['count'] += event.get('count',1)
            else:
                self.pending[key] = dict(event, message_id=None, count=event.get('count',1))
            self.flush_pending()
        else:
            self.write(json.dumps(event)+'\n')

    def flush_pending(self, force=False):
        if force or self.clock()-self.last >= 1:
            for event in self.pending.values(): self.write(json.dumps(event)+'\n')
            self.pending.clear()
            self.last = self.clock()

    def close(self):
        try:self.flush_pending(force=True)
        finally:self.handler.close()
