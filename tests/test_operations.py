import json
from unittest.mock import patch

import pytest

from scripts.mock_gateway import telemetry
from server.storage import Inbox
from server.validation import validate


def obj():
    return validate(json.dumps(telemetry("node_01")).encode())


def test_inbox_capacity_preserves_duplicates_and_retries(tmp_path):
    inbox = Inbox(tmp_path / "inbox.sqlite3")
    first, second = obj(), obj()
    assert inbox.accept(first, max_pending=1)
    assert not inbox.accept(first, max_pending=1)
    with pytest.raises(OSError, match="capacity"):
        inbox.accept(second, max_pending=1)
    assert inbox.counts() == {"pending": 1, "delivered": 0, "quarantined": 0}
    inbox.delivered(first["device_id"], first["message_id"])
    assert inbox.accept(second, max_pending=1)
    inbox.quarantine(second["device_id"], second["message_id"])
    assert inbox.counts() == {"pending": 0, "delivered": 1, "quarantined": 1}
    inbox.close()


def test_disk_reserve_fails_before_durable_acceptance(tmp_path):
    inbox = Inbox(tmp_path / "inbox.sqlite3")
    with patch("server.storage.shutil.disk_usage") as disk:
        disk.return_value.free = 0
        with pytest.raises(OSError, match="disk reserve"):
            inbox.accept(obj(), min_free_bytes=1)
    assert inbox.pending() is None
    inbox.close()
