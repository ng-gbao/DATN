"""Metadata reaches durable admission; forwarding QoS cannot upgrade source QoS."""
import json
from types import SimpleNamespace
import pytest
from gateway.ingress import Ingress
from scripts.node import payload

@pytest.mark.parametrize('qos,retain,reason', [(0,False,'SOURCE_QOS_NOT_SUPPORTED'),
    (None,False,'SOURCE_QOS_NOT_SUPPORTED'),(1,True,'RETAINED_PUBLICATION'),(1,False,'FORWARDED_CONFIRMED')])
def test_metadata_survives_queue_before_atomic_acceptance(processor,qos,retain,reason):
    p,out=processor
    raw=payload()
    ingress=Ingress(2048,10000)
    assert ingress.put(SimpleNamespace(topic='node/node_01/data',payload=raw,qos=qos,retain=retain))
    assert p.process(*ingress.get())==reason
    assert len(out)==(reason=='FORWARDED_CONFIRMED')
    assert p.counts['accepted']==len(out)
    assert p.outbox.pending==0
    if not out:
        # Rejected flags must not claim UUID: the exact same data remains admissible.
        assert p.process('node/node_01/data',raw,1,False)=='FORWARDED_CONFIRMED'


def test_missing_metadata_fails_closed(processor):
    p,out=processor; ingress=Ingress(2048,10000)
    assert ingress.put(SimpleNamespace(topic='node/node_01/data',payload=payload()))
    assert p.process(*ingress.get())=='SOURCE_QOS_NOT_SUPPORTED'
    assert not out
