"""Reconcile bounded qualification evidence and calculate explicit metric boundaries."""
import collections
import csv
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import re
import statistics
import sys


def jsonlines(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def read_influx(path):
    rows = collections.defaultdict(dict)
    header = dtype = []
    for row in csv.reader(path.open()):
        if not row:
            continue
        if row[0]=="#datatype":
            dtype=row
        elif "_field" in row and "_value" in row:
            header=row
        elif row[0] and row[0].startswith("#"):
            continue
        elif header:
            point=dict(zip(header,row))
            key=point["message_id"]
            field=point["_field"]
            if field in rows[key]:
                raise ValueError("more than one value for expected point and field")
            rows[key][field]=(point,dtype[header.index("_value")])
    return rows


def clock_bound(path):
    text=path.read_text()
    number=lambda label: float(re.search(rf"^{label}\s*:\s*([0-9.]+)",text,re.M)[1])
    assert re.search(r"Leap status\s*:\s*Normal",text)
    return 1000*(number("System time")+number("Root dispersion")+number("Root delay")/2)


def resource(path):
    decoder=json.JSONDecoder()
    text=path.read_text()
    result=[]
    while text.strip():
        item,end=decoder.raw_decode(text.lstrip())
        result.append(item)
        text=text.lstrip()[end:]
    return result


def summarize(root):
    offered=jsonlines(root/"offered.jsonl")
    if (root/"offered-outage.jsonl").exists():
        offered+=jsonlines(root/"offered-outage.jsonl")
    expected={x["application_id"]:json.loads(bytes.fromhex(x["payload_hex"])) for x in offered if x["case"]=="valid"}
    inbox={mid:(device,line,delivered) for device,mid,line,delivered in json.loads((root/"inbox.json").read_text())}
    points=read_influx(root/"influx.csv")
    assert expected.keys()==points.keys()==inbox.keys()
    for mid, obj in expected.items():
        device, line, delivered=inbox[mid]
        assert device==obj["device_id"] and delivered==1
        fields=points[mid]
        assert set(fields)==set(obj["measurements"])|{"source_timestamp","source_message_id","processed_at"}
        for name,(point,dtype) in fields.items():
            assert point["device_id"]==device and point["message_id"]==mid
            assert datetime.fromisoformat(point["_time"])==datetime.fromisoformat(obj["timestamp"])
            if name in obj["measurements"]:
                assert dtype==("long" if name=="aqi" else "double")
                assert Decimal(point["_value"])==Decimal(str(obj["measurements"][name]))
            elif name=="source_timestamp":
                assert point["_value"]==obj["timestamp"]
            elif name=="source_message_id":
                assert point["_value"]==mid
    gateway=json.loads((root/"gateway-final.json").read_text())
    server=json.loads((root/"consumer-final.json").read_text())
    assert gateway["outbox"]["pending"]==server["pending"]==server["quarantined"]==0
    stats=collections.defaultdict(collections.Counter)
    with (root/"ip-headers.csv").open() as file:
        for row in csv.DictReader(file):
            d=stats[row["direction"]]
            d["packets"]+=1
            for key in ("ip_bytes","ip_header_bytes","tcp_header_bytes","tcp_payload_bytes","duplicate_seq_bytes"):
                d[key]+=int(row[key])
            d["syn_packets"]+=bool(int(row["flags"])&2)
    captures=(root/"capture.txt").read_text()
    captured=int(re.search(r"(\d+) packets captured",captures)[1])
    drops=int(re.search(r"(\d+) packets dropped by kernel",captures)[1])
    assert captured==sum(d["packets"] for d in stats.values()) and drops==0 and len(stats)==2
    sizes=collections.defaultdict(list)
    for row in offered:
        sizes[row["raw_digest"]].append(row)
    results=dict(offered=len(offered),valid_offered=len(expected),influx_unique=len(points),
                 invalid_stored=len(set(points)-set(expected)),network=dict(stats),kernel_drops=drops,
                 raw_offered_bytes=sum(row["bytes"] for row in offered),
                 ip_bytes_per_offered=sum(row["ip_bytes"] for row in stats.values())/len(offered),
                 ip_bytes_per_unique_stored=sum(row["ip_bytes"] for row in stats.values())/len(points),
                 gateway_outage=json.loads((root/"gateway-outage.json").read_text())["outbox"] if
                 (root/"gateway-outage.json").exists() else None)
    start, active, after = (resource(root/f"resource-{phase}.txt")
                            for phase in ("idle","active","after"))
    measurements=[]
    for interval, (earlier, later) in {
            "idle_to_active": (start, active), "active_to_after": (active, after),
            "whole_sampled_window": (start, after)}.items():
        for index, host in ((0,"pi"),(2,"ubuntu_host"),(3,"consumer_container")):
            before, end = earlier[index], later[index]
            duration=(end["monotonic_ns"]-before["monotonic_ns"])/1e9
            processes={p["pid"]:p for p in before["processes"]}
            for proc in end["processes"]:
                if proc["pid"] not in processes or "user_ticks" not in proc:
                    continue
                initial=processes[proc["pid"]]
                user=(proc["user_ticks"]-initial["user_ticks"])/before["ticks_hz"]
                system=(proc["system_ticks"]-initial["system_ticks"])/before["ticks_hz"]
                cpu=user+system
                measurements.append(dict(host=host,interval=interval,process=proc["comm"],pid=proc["pid"],
                                         window_seconds=duration,cpu_seconds=cpu,user_seconds=user,system_seconds=system,
                                         percent_one_core=cpu/duration*100,
                                         cpu_seconds_per_unique_stored=(cpu/len(points) if interval=="whole_sampled_window" else None),
                                         final_rss_kib=proc["rss_kib"],cgroup_memory_peak=proc["counters"]["memory.peak"]))
    results["resource_processes"]=measurements
    results["pi_temperature_millic_samples"]=[item[0]["temperature_millic"] for item in (start,active,after)]
    results["pi_ram_available_kib_samples"]=[item[0]["available_kib"] for item in (start,active,after)]
    results["valid_acceptance_ratio"]=len(points)/len(expected)
    results["delivery_ratio"]=len(points)/len(expected)
    if (root/"gateway-trace.jsonl").exists():
        trace=jsonlines(root/"gateway-trace.jsonl")
        consumer=jsonlines(root/"server-trace.jsonl")
        publisher=[x for path in sorted(root.glob("publisher-*.jsonl")) for x in jsonlines(path)]
        received=[e for e in trace if e["event"]=="gateway_receive"]
        assert len(received)==len(offered)
        assert sum(e["event"]=="publisher_puback" for e in publisher)==len(offered)
        decisions=[e for e in trace+consumer if e["event"] in ("application_decision","server_decision")]
        assert collections.Counter(e["reason"] for e in decisions)=={
            "ACCEPTED":len(expected),"INVALID_JSON":len(offered)//7,
            "SCHEMA_INVALID":len(offered)//7,"REPLAY_DETECTED":len(offered)//7}
        assert all(json.loads(path.read_text())["dropped"]==0 and json.loads(path.read_text())["errors"]==0
                   for path in root.glob("*.status.json"))
        by_id={e["application_id"]:e for e in consumer if e["event"]=="influx_http_success"}
        by_occurrence={e["occurrence_id"]:e for e in received}
        starts={e["occurrence_id"]:e for e in trace if e["event"]=="validation_start"}
        dequeued={e["occurrence_id"]:e for e in trace if e["event"]=="ingress_dequeue"}
        durable=[e for e in trace if e["event"] in ("outbox_commit","raw_spool_commit")]
        pub=[e for e in publisher if e["event"]=="publisher_attempt"]
        stats_ms=collections.defaultdict(list)
        uncertain=0
        for mid, obj in expected.items():
            checksum=next(item["raw_digest"] for item in offered if item["application_id"]==mid and item["case"]=="valid")
            if len(sizes[checksum])>1:
                uncertain+=1
                continue
            source=next(e for e in received if e["raw_digest"]==checksum)
            send=next(e for e in pub if e["raw_digest"]==checksum)
            stored=by_id[mid]
            stats_ms["gateway_to_influx"].append((stored["utc_ns"]-source["arrival_utc_ns"])/1e6)
            stats_ms["publish_attempt_to_influx"].append((stored["utc_ns"]-send["utc_ns"])/1e6)
        for key,leave in dequeued.items():
            stats_ms["gateway_queue"].append((leave["monotonic_ns"]-by_occurrence[key]["arrival_monotonic_ns"])/1e6)
        for e in trace:
            if e["event"]=="validation_end":
                stats_ms["gateway_validation"].append((e["monotonic_ns"]-starts[e["occurrence_id"]]["monotonic_ns"])/1e6)
        for label, seq, begin, stop, key in (
            ("server_validation",consumer,"validation_start","validation_end","occurrence_id"),
            ("server_commit",consumer,"server_commit_start","server_commit","application_id"),
            ("gateway_commit",trace,"raw_spool_commit_start","raw_spool_commit","occurrence_id"),
            ("gateway_commit",trace,"outbox_commit_start","outbox_commit","occurrence_id"),
            ("uplink_attempt_to_result",trace,"forward_attempt","uplink_result","uplink_digest"),
            ("influx_write",consumer,"influx_write_attempt","influx_http_success","application_id")):
            pending={}
            for row in seq:
                if row.get(key) is None:
                    continue
                if row["event"]==begin:
                    pending[row[key]]=row["monotonic_ns"]
                elif row["event"]==stop and row[key] in pending:
                    stats_ms[label].append((row["monotonic_ns"]-pending.pop(row[key]))/1e6)
        mode_topic = "experiment/gw_01/raw" if any(e["event"]=="raw_spool_commit" for e in durable) else "gateway/forward"
        first_attempt = {}
        for e in trace:
            if e["event"]=="forward_attempt":
                first_attempt.setdefault(e["uplink_digest"],e["bytes"])
        def mqtt_publish_frame_size(payload):
            remaining=2+len(mode_topic.encode())+2+payload
            return 1+(1 if remaining<128 else 2)+remaining
        measured_window=(max(e["monotonic_ns"] for e in publisher if e["event"]=="publisher_puback")
                         - min(e["monotonic_ns"] for e in pub))/1e9
        results.update(publisher_first_attempt_to_last_puback_seconds=measured_window,
                       durable_cohort_goodput_per_offer_window=len(points)/measured_window,
                       mqtt_qos1_publish_bytes_one_per_distinct_frame=sum(map(mqtt_publish_frame_size,first_attempt.values())),
                       rules=collections.Counter(e["reason"] for e in decisions),
                       ambiguous_source_latency_exclusions=uncertain,
                       application_bytes=sum(e.get("bytes",0) for e in durable) if
                       any(e["event"]=="raw_spool_commit" for e in durable) else
                       sum(e["bytes"] for e in trace if e["event"]=="forward_attempt"),
                       uplink_attempt_application_bytes=sum(e["bytes"] for e in trace if e["event"]=="forward_attempt"),
                       envelope_metadata_bytes=sum(e.get("envelope_bytes",0) for e in durable),
                       clock_cross_host_bound_ms=clock_bound(root/"ubuntu-clock.txt")+clock_bound(root/"pi-clock.txt"),
                       latency_ms={key:dict(count=len(values),median=statistics.median(values),max=max(values))
                                   for key,values in stats_ms.items()})
    return results


if __name__=="__main__":
    print(json.dumps(summarize(Path(sys.argv[1])),indent=2))
