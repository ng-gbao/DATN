"""Real local broker enforcement, plus retained-store delivery qualification."""
import json
import time
import pytest
from scripts.node import payload
from tests.conftest import wait_for


def test_qos0_rejected_then_same_uuid_qos1_accepted(harness):
    node=harness.client('node_01'); raw=payload()
    info=node.client.publish('node/node_01/data',raw,qos=0,retain=False)
    info.wait_for_publish(3)
    wait_for(lambda:any(e['reason_code']=='SOURCE_QOS_NOT_SUPPORTED' for e in harness.events()))
    assert not harness.received
    assert harness.summary().get('accepted',0)==0
    assert node.publish('node/node_01/data',raw)=='FORWARDED_CONFIRMED'
    wait_for(lambda:len(harness.received)==1)
    assert harness.received[0]['message_id']==json.loads(raw)['message_id']


def test_retained_live_publish_is_prohibited_by_broker(harness):
    node=harness.client('node_01'); raw=payload()
    node.client.publish('node/node_01/data',raw,qos=1,retain=True)
    wait_for(lambda:'retained' in harness.brokers.logs('local').lower() or not node.connected.is_set())
    time.sleep(.2)
    assert not harness.received
    assert harness.summary().get('accepted',0)==0
    # A fresh subscription cannot obtain a retained value from the denied attempt.
    captured=[]
    observer=harness.client('gateway_local',topic='node/+/data',handler=lambda m:captured.append(m))
    time.sleep(.2)
    assert not captured


def test_previously_retained_delivery_rejected_before_durable_acceptance(harness):
    # Deliberately emulate a legacy misconfigured broker in the disposable sandbox.
    # The production template remains retain-disabled; never edit deployed brokers.
    broker=harness.brokers
    conf=broker.root/'.local/runtime/local.conf'
    original=conf.read_text()
    harness.stop(); broker.stop('local')
    conf.write_text(original.replace('retain_available false','retain_available true'))
    try:
        broker.start('local')
        node=harness.client('node_01'); raw=payload()
        assert node.client.publish('node/node_01/data',raw,qos=1,retain=True).wait_for_publish(3) is None
        observed=[]
        reader=harness.client('gateway_local',topic='node/+/data',handler=lambda m:observed.append((m.qos,m.retain)))
        wait_for(lambda:bool(observed))
        assert observed[0]==(1,True)
        reader.close()
        harness.start()
        wait_for(lambda:any(e['reason_code']=='RETAINED_PUBLICATION' for e in harness.events()))
        assert not harness.received
        assert harness.summary().get('accepted',0)==0
        # Clear only the synthetic retained topic while broker policy is deliberately permissive.
        node.client.publish('node/node_01/data',b'',qos=1,retain=True).wait_for_publish(3)
    finally:
        harness.stop(); broker.stop('local'); conf.write_text(original); broker.start('local')
