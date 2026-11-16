"""VM-only benchmark: two concurrent MQTT publishers at three per-device rates."""
import csv
import json
import os
import random
import statistics
import threading
import time
from pathlib import Path
from tests.conftest import wait_for
from scripts.node import payload
import pytest

def usage(pid):
    fields=Path(f"/proc/{pid}/stat").read_text().split()
    rss=int(next(l.split()[1] for l in Path(f"/proc/{pid}/status").read_text().splitlines() if l.startswith("VmRSS:")))
    return (int(fields[13])+int(fields[14]))/os.sysconf("SC_CLK_TCK"),rss

@pytest.mark.parametrize("rate",[2,5,30])
def test_AT24_stress(harness,rate):
    h=harness
    clients=[h.client(d) for d in ["node_01","node_02"]]
    count=30
    errors=[]
    def publish(index):
        rng=random.Random(100+index)
        device=f"node_0{index+1}"
        deadline=time.monotonic()
        try:
            for _ in range(count):
                assert clients[index].publish(f"node/{device}/data",payload(device,rng))=="FORWARDED_CONFIRMED"
                deadline+=1/rate
                time.sleep(max(0,deadline-time.monotonic()))
        except BaseException as e: errors.append(repr(e))
    cpu0,rss0=usage(h.proc.pid)
    start=time.monotonic()
    threads=[threading.Thread(target=publish,args=(i,)) for i in range(2)]
    for t in threads:t.start()
    peak=rss0
    while any(t.is_alive() for t in threads):
        peak=max(peak,usage(h.proc.pid)[1])
        time.sleep(.05)
    for t in threads:t.join()
    assert not errors,errors
    wait_for(lambda:h.summary().get("received")==2*count,15)
    # Durable acceptance may run ahead of paced delivery. Require every accepted
    # message to drain, then reconcile both counters and actual receiver copies.
    wait_for(lambda:h.summary().get('outbox',{}).get('pending')==0 and
                    h.summary().get('accepted')==h.summary().get('forwarded_confirmed'),20)
    summary=h.summary()
    wait_for(lambda:len(h.received)==summary["forwarded_confirmed"])
    duration=time.monotonic()-start
    cpu1,rss1=usage(h.proc.pid)
    lat=[e["latency_ms"] for e in h.events() if e["reason_code"]!="ACCEPTED"]
    rejected=sum(summary["rejected_by_reason"].values())
    assert summary["received"]==summary["accepted"]+rejected
    assert summary["accepted"]==summary["forwarded_confirmed"]+summary["forward_failed"]
    assert summary["forward_failed"]==0
    if rate==30:assert rejected>0
    else:assert rejected==0
    record=dict(per_device_rate=rate,sent=2*count,received=summary["received"],accepted=summary["accepted"],
                rejected=rejected,forwarded=summary["forwarded_confirmed"],receiver_count=len(h.received),
                duration_s=duration,input_throughput=2*count/duration,
                forwarded_throughput=summary["forwarded_confirmed"]/duration,
                latency_mean_ms=statistics.mean(lat),latency_p95_ms=sorted(lat)[int(.95*(len(lat)-1))],
                latency_max_ms=max(lat),cpu_percent_one_core=100*(cpu1-cpu0)/duration,peak_sampled_rss_kib=max(peak,rss1))
    Path(f".local/reports/stress-{rate}.json").write_text(json.dumps(record,indent=2))
    with Path(f".local/reports/stress-{rate}.csv").open("w") as f:
        w=csv.DictWriter(f,fieldnames=record);w.writeheader();w.writerow(record)
