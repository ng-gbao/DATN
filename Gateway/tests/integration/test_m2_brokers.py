"""Exercise explicit M2 selection through the normal isolated MQTT runtime."""
import json
import random

from scripts.node import payload
from tests.conftest import wait_for


def test_m2_tls_delivery_and_replay(harness):
    h = harness
    h.stop()
    with h.file.open('a') as config:
        config.write('\n[outbox]\nattempt_start_pacing = true\n')
    h.start()
    rng = random.Random(20261117)
    messages = [payload(device, rng=rng) for device in ('node_01', 'node_02', 'node_01', 'node_02')]
    expected = [json.loads(raw) for raw in messages]
    clients = {device: h.client(device) for device in ('node_01', 'node_02')}
    for raw, data in zip(messages, expected):
        assert clients[data['device_id']].publish(f"node/{data['device_id']}/data", raw) == 'FORWARDED_CONFIRMED'
    wait_for(lambda: h.summary().get('forwarded_confirmed') == 4 and len(h.received) == 4, 10)
    assert {x['message_id'] for x in h.received} == {x['message_id'] for x in expected}
    assert h.summary()['outbox']['pending'] == 0
    h.send('node_01', messages[0])
    h.send('node_01', b'{')
    wait_for(lambda: h.summary().get('rejected_by_reason', {}).get('REPLAY_DETECTED') == 1
             and h.summary().get('rejected_by_reason', {}).get('INVALID_JSON') == 1)
    assert h.summary()['accepted'] == 4 and len(h.received) == 4
