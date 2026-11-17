"""Mixed telemetry over the isolated local and TLS brokers, never live ports."""

import json
from pathlib import Path
from uuid import uuid4

import pytest

from gateway.processing import utc
from tests.conftest import wait_for


@pytest.mark.parametrize("fixture", [
    "mixed-node01-core.json", "mixed-node01-extended.json", "diagnostics-only-node01.json",
])
def test_mixed_forward_and_replay_after_restart(harness, fixture):
    obj = json.loads((Path("tests/fixtures/m04/fixtures") / fixture).read_text())
    obj.update(timestamp=utc(), message_id=str(uuid4()).upper())
    raw = json.dumps(obj).encode()
    harness.send("node_01", raw)
    wait_for(lambda: len(harness.received) == 1)
    forwarded = harness.received[0]
    assert {k: forwarded[k] for k in obj} == obj
    assert set(forwarded) == set(obj) | {"gateway_id", "processed_at"}
    wait_for(lambda: harness.summary().get("outbox", {}).get("pending") == 0)
    harness.stop()
    harness.start()
    harness.send("node_01", raw)
    wait_for(lambda: any(e["reason_code"] == "REPLAY_DETECTED" for e in harness.events()))
    assert len(harness.received) == 1


def test_mixed_diagnostic_contradiction_never_forwarded(harness):
    obj = dict(device_id="node_01", message_id=str(uuid4()), timestamp=utc(),
               measurements={"ina219_current_ma": 25, "ina219_out_of_range": 1})
    harness.send("node_01", json.dumps(obj).encode())
    wait_for(lambda: any(e["reason_code"] == "SCHEMA_INVALID" for e in harness.events()))
    assert not harness.received
    wait_for(lambda: harness.summary().get("accepted") == 0)
