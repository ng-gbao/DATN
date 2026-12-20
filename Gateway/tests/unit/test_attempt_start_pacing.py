"""M2 pacing with the real Forwarder and a deterministic MQTT message-info."""
import json
import random
from types import SimpleNamespace

import paho.mqtt.client as mqtt
import pytest

from gateway.mqtt import Forwarder
from gateway.processing import Processor
from scripts.node import payload


class Transport:
    def __init__(self, config, ack_delay):
        self.rng = random.Random(20261117)
        self.now = 10.0
        self.connected = True
        self.ack_delay = ack_delay
        self.outcome = 'FORWARDED_CONFIRMED'
        self.rc = mqtt.MQTT_ERR_SUCCESS
        self.starts = []
        self.info = None
        self.sender = Forwarder.__new__(Forwarder)
        self.sender.c = config['server_mqtt']
        self.sender.active = None
        self.sender.connection = SimpleNamespace(
            ready=SimpleNamespace(is_set=lambda: self.connected),
            client=SimpleNamespace(publish=self.publish), confirm=self.confirm)
        self.processor = Processor(config, self.sender, clock=lambda: self.now, auto_forward=False)

    def publish(self, topic, data, *, qos, retain):
        assert qos == 1 and retain is False
        assert self.sender.active is None
        assert self.processor.outbox.head()[3] == data
        self.starts.append((self.now, json.loads(data)['message_id']))
        self.info = SimpleNamespace(rc=self.rc, published=False)
        self.info.is_published = lambda: self.info.published
        return self.info

    def confirm(self, info, timeout):
        assert self.sender.active[1] is info
        assert self.processor.outbox.pending > 0
        self.now += self.ack_delay
        if self.outcome == 'FORWARDED_CONFIRMED':
            info.published = True
        return self.outcome

    def accept(self, device='node_01'):
        data = payload(device, rng=self.rng)
        assert self.processor.process(f'node/{device}/data', data) == 'ACCEPTED'
        return json.loads(data)['message_id'], data


@pytest.mark.parametrize('delay', [0.02, 0.1, 0.18])
@pytest.mark.parametrize('m2', [False, True])
def test_pacing_short_long_ack_and_legacy(config, delay, m2):
    if m2:
        config['outbox']['attempt_start_pacing'] = True
    t = Transport(config, delay)
    p = t.processor
    try:
        first, _ = t.accept()
        second, _ = t.accept('node_02')
        assert p.drain(limit=1) == 'FORWARDED_CONFIRMED'
        assert p.outbox.pending == 1
        deadline = 10.1 if m2 else 10.0 + delay + 0.1
        assert p.next_send == pytest.approx(deadline)
        if t.now < deadline:
            t.now = deadline - 0.0001
            assert p.drain() is None
            t.now = deadline
        assert p.drain(limit=1) == 'FORWARDED_CONFIRMED'
        assert [mid for _, mid in t.starts] == [first, second]
        assert t.starts[1][0] >= t.starts[0][0] + 0.1
        assert p.outbox.pending == 0
    finally:
        p.close()


def test_m2_no_catch_up_even_for_unpaced_caller(config):
    config['outbox']['attempt_start_pacing'] = True
    t = Transport(config, 0.01)
    p = t.processor
    try:
        for _ in range(3):
            t.accept()
        assert p.drain() == 'FORWARDED_CONFIRMED'
        t.now = 50.0
        assert p.drain(paced=False) == 'FORWARDED_CONFIRMED'
        assert len(t.starts) == 2 and p.outbox.pending == 1
        assert p.drain(paced=False) is None
        t.now = 50.1
        assert p.drain() == 'FORWARDED_CONFIRMED'
        assert [stamp for stamp, _ in t.starts] == [10.0, 50.0, 50.1]
    finally:
        p.close()


@pytest.mark.parametrize('rc', [mqtt.MQTT_ERR_SUCCESS, mqtt.MQTT_ERR_NO_CONN])
def test_m2_uncertain_ack_reconnect_and_durable_fifo(config, rc):
    config['outbox']['attempt_start_pacing'] = True
    t = Transport(config, 0.02)
    p = t.processor
    try:
        first, data = t.accept()
        second, _ = t.accept('node_02')
        original = p.outbox.head()[3]
        t.rc = rc
        t.outcome = 'FORWARD_TIMEOUT'
        assert p.drain() == 'FORWARD_TIMEOUT'
        deadline = p.next_send
        retry = p.retry_at
        assert retry == pytest.approx(11.02)
        assert p.outbox.pending == 2 and p.outbox.head()[3] == original
        info = t.info
        assert p.drain() is None
        t.connected = False
        assert p.drain() is None
        t.connected = True
        assert p.drain() is None  # reconnect bypasses backoff, not the minimum spacing
        t.now = 10.1
        assert p.drain() == 'FORWARD_TIMEOUT'
        assert t.sender.active[1] is info and len(t.starts) == 1
        assert p.next_send == deadline and p.retry_at == pytest.approx(12.12)
        # A late ACK confirms the retained object, without a new publish.
        info.published = True
        t.now = p.retry_at
        t.outcome = 'FORWARDED_CONFIRMED'
        t.rc = mqtt.MQTT_ERR_SUCCESS
        assert p.drain(limit=1) == 'FORWARDED_CONFIRMED'
        assert p.outbox.pending == 1 and len(t.starts) == 1
        assert p.process('node/node_01/data', data) == 'REPLAY_DETECTED'
        assert p.process('node/node_01/data', b'{') == 'INVALID_JSON'
        assert p.drain() == 'FORWARDED_CONFIRMED'
        assert [mid for _, mid in t.starts] == [first, second]
        assert p.outbox.pending == 0 and p.counts['forwarded_confirmed'] == 2
    finally:
        p.close()
