"""Reconcile retained M11 data. No inputs are read from production endpoints."""
import collections as C
import csv
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import re
import statistics as S
import sys

from restart_gap import identify

NS=1_000_000_000
REGISTRY={item["name"]:item["influx_type"] for item in
          json.loads(Path(__file__).with_name("registry.json").read_text())["measurements"]}


def lines(path):
    if not path.is_file(): return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def obj(path, default=None):
    return json.loads(path.read_text()) if path.is_file() and path.stat().st_size else default


def pct(seq):
    if not seq: return dict(n=0,p50=None,p95=None,p99=None,max=None)
    ordered=sorted(seq)
    def interpolate(p):
        i=(len(ordered)-1)*p
        low=int(i)
        return ordered[low]+(ordered[min(low+1,len(ordered)-1)]-ordered[low])*(i-low)
    return dict(n=len(seq),p50=interpolate(.5),p95=interpolate(.95),p99=interpolate(.99),max=ordered[-1])


def load_influx(path):
    result=C.defaultdict(list)
    if not path.is_file(): return result
    header=dtype=[]
    with path.open() as file:
        for row in csv.reader(file):
            if not row: continue
            if row[0]=="#datatype":
                dtype=row
            elif "_field" in row and "_value" in row:
                header=row
            elif not row[0].startswith("#") and header:
                point=dict(zip(header,row))
                if "message_id" in point:
                    result[point["device_id"],point["message_id"]].append((point,dtype[header.index("_value")]))
    return result


def clock_uncertainty(path):
    text=path.read_text()
    if not re.search(r"Leap status\s*:\s*Normal",text): return None
    value=lambda label: float(re.search(rf"^{label}\s*:\s*([0-9.]+)",text,re.M)[1])
    return (value("System time")+value("Root dispersion")+value("Root delay")/2)*1000


def divide(n,d):
    return n/d if d else None


def cpu_samples(samples,source,start,end):
    series=C.defaultdict(list)
    for sample in samples:
        for process in sample.get("processes",[]):
            if "user_ticks" not in process: continue
            series[process["pid"]].append((sample,process))
    results=[]
    for pid,rows in series.items():
        if len(rows)<2: continue
        for window,lower,upper in (("full",0,10**30),("offer",start,end)):
            eligible=[row for row in rows if lower<=row[0]["utc_ns"]<upper]
            if len(eligible)<2: continue
            a,first=eligible[0]; b,last=eligible[-1]
            duration=(b["monotonic_ns"]-a["monotonic_ns"])/NS
            hz=a.get("ticks_hz",100)
            user=(last["user_ticks"]-first["user_ticks"])/hz
            system=(last["system_ticks"]-first["system_ticks"])/hz
            results.append(dict(host=source,role=last["comm"],pid=pid,window=window,
                seconds=duration,user_cpu_s=user,system_cpu_s=system,cpu_s=user+system,
                percent_one_core=divide(100*(user+system),duration),
                rss_peak_kib=max((p.get("rss_kib") or 0 for _,p in eligible)),
                cgroup_peak_bytes=max(int(p["counters"].get("memory.peak") or 0) for _,p in eligible)))
    return results


def analyze(path):
    execution=obj(path/"execution.json",{})
    config=obj(path/"config.json",execution)
    result=dict(id=path.name,group=config.get("group"),scenario=config.get("scenario"),mode=config.get("model"),
                rep=config.get("rep"),rate=config.get("rate"),devices=config.get("devices"),trace=config.get("trace"),
                execution=execution.get("result","IN PROGRESS"),issue=execution.get("issue"),
                collection_errors=execution.get("collection_errors",[]))
    pub=lines(path/"publisher.jsonl")
    gt=lines(path/"gateway-trace.jsonl")
    st=lines(path/"server-trace.jsonl")
    phases={event["event"]:event["utc_ns"] for event in lines(path/"phases.jsonl")}
    attempts=[e for e in pub if e["event"]=="source_attempt"]
    measurement=[e for e in attempts if e["phase"]=="offer"]
    starts=[e for e in pub if e["event"]=="schedule_start"]
    if not starts:
        return result
    timing=starts[0]
    start=timing["utc_ns"]+timing["scheduled_monotonic_ns"]-timing["monotonic_ns"]+timing["warm_s"]*NS
    end=start+timing["offer_s"]*NS
    stop_events=[e for e in pub if e["event"]=="schedule_end"]
    actual_end=min(end,stop_events[-1]["utc_ns"]) if stop_events and stop_events[-1]["interrupted"] else end
    schedule_complete=bool(stop_events and not stop_events[-1]["interrupted"])
    duration=max(0,(actual_end-start)/NS)
    result.update(schedule_complete=schedule_complete,offer_seconds=duration,
        planned_offer_seconds=timing["offer_s"],offer_start_ns=start,offer_end_ns=actual_end,
        offered=len(measurement),valid_offered=sum(e["category"]=="valid" for e in measurement),
        scheduled_rate=float(config["rate"])*int(config["devices"]),
        offered_per_s=divide(len(measurement),duration),
        source_bytes=sum(e["bytes"] for e in measurement),all_offered=len(attempts),
        publisher_lag_ms=pct([e["schedule_lag_ms"] for e in measurement]))
    pub_by_id={e["source_id"]:e for e in attempts}
    returns={e["source_id"]:e for e in pub if e["event"]=="source_return"}
    result["publish_failures"]=sum(returns.get(e["source_id"],{}).get("rc") not in (0,4) for e in measurement)
    result["publish_deferred"]=sum(returns.get(e["source_id"],{}).get("rc")==4 for e in measurement)
    confirmed={e["source_id"]:e for e in pub if e["event"]=="source_puback" and e.get("source_id") in pub_by_id}
    result["broker_confirmed"]=sum(e["source_id"] in confirmed for e in measurement)
    result["publish_unconfirmed"]=len(measurement)-result["broker_confirmed"]-result["publish_failures"]
    result["broker_confirmed_per_s"]=divide(result["broker_confirmed"],duration)
    g_by_digest=C.defaultdict(list)
    for e in gt:
        if e["event"]=="gateway_receive":
            g_by_digest[e["raw_digest"]].append(e)
    p_by_digest=C.defaultdict(list)
    for e in attempts:
        p_by_digest[e["raw_digest"]].append(e)
    pairs={}
    ambiguous=set()
    for checksum,pubs in p_by_digest.items():
        rec=g_by_digest[checksum]
        if len(pubs)==len(rec)==1:
            pairs[pubs[0]["source_id"]]=rec[0]
        else:
            ambiguous.update(e["source_id"] for e in pubs)
    offered_ids={e["source_id"] for e in measurement}
    incoming={g["occurrence_id"]:key for key,g in pairs.items()}
    groups={
        g["occurrence_id"]:p_by_digest[digest][0]["phase"]
        for digest,receives in g_by_digest.items()
        for g in receives
        if p_by_digest[digest] and len({p["phase"] for p in p_by_digest[digest]})==1}
    by_occ_id={g["occurrence_id"]:g for rows in g_by_digest.values() for g in rows}
    app=[e for e in (st if config["model"]=="m0" else gt) if
         e["event"]==("server_decision" if config["model"]=="m0" else "application_decision")
         and not e.get("retransmit")]
    app_offer=[e for e in app if groups.get(e.get("occurrence_id"))=="offer"]
    decisions=C.Counter(e["reason"] for e in app_offer)
    per_device=C.defaultdict(C.Counter)
    for e in measurement:
        per_device[e["device"]]["offered"]+=1
        if e["source_id"] in confirmed:
            per_device[e["device"]]["broker_confirmed"]+=1
    for e in app_offer:
        received=by_occ_id.get(e.get("occurrence_id"))
        if received and received.get("topic","").startswith("node/"):
            device=received["topic"].split("/")[1]
            per_device[device][e["reason"]]+=1
    result["per_device"]={k:dict(v) for k,v in per_device.items()}
    accepts=[e for e in app_offer if e.get("reason")=="ACCEPTED"]
    oracle={e["application_id"]:e for e in measurement if e["category"]=="valid"}
    eligible={e["application_id"]:e for e in attempts if e["category"]=="valid"}
    accepted_valid={e["application_id"] for e in accepts if e["application_id"] in oracle}
    result.update(gateway_received=sum(v=="offer" for v in groups.values()),
                  gateway_observed_all=sum(map(len,g_by_digest.values())),ambiguous_source_joins=len(ambiguous&offered_ids),
                  ingress_drops=sum(e["event"]=="ingress_drop" and groups.get(e.get("occurrence_id"))=="offer" for e in gt),
                  decisions=dict(decisions),accepted=len(accepts),valid_accepted=len(accepted_valid),
                  invalid_accepted=sum(e.get("application_id") not in eligible for e in accepts),
                  valid_acceptance_ratio=divide(len(accepted_valid),len(oracle)),
                  application_replay_rejects=decisions["REPLAY_DETECTED"],
                  transport_retransmits=sum(bool(e.get("retransmit")) for e in st if e["event"]=="server_decision"),
                  raw_durable_offer=sum(e["event"]=="raw_spool_commit" and groups.get(e.get("occurrence_id"))=="offer" for e in gt),
                  fixed_window_accepts=sum(e["reason"]=="ACCEPTED" and start<=e["utc_ns"]<actual_end for e in app),
                  trace_events={"gateway":len(gt),"server":len(st)})
    result["accept_per_s"]=divide(result["fixed_window_accepts"],duration)
    gap=identify(path,pub) if config["group"]=="restart" else None
    if gap:
        result["broker_confirmed_not_seen_during_restart"]=len(gap["occurrences"])
        result["structurally_valid_not_seen_during_restart"]=gap["structurally_valid"]
        result["subscriber_gap_ms"]=(gap["end_ns"]-gap["start_ns"])/1e6
    frames=[e for e in gt if e["event"]=="forward_attempt" and groups.get(e["occurrence_id"])=="offer"]
    m0=[e for e in gt if e["event"]=="raw_spool_commit" and groups.get(e["occurrence_id"])=="offer"]
    unique_frames={e["uplink_digest"]:e["bytes"] for e in frames}
    result["m0_envelope_bytes"]=sum(e["envelope_bytes"] for e in m0) if config["model"]=="m0" else None
    result["m1_forwarded_bytes"]=sum(unique_frames.values()) if config["model"]=="m1" else None
    result["uplink_application_bytes"]=sum(unique_frames.values())
    result["forward_attempts"]=len(frames)
    result["uplink_confirmed"]=sum(e["event"]=="uplink_result" and e.get("reason")=="FORWARDED_CONFIRMED"
                                   and groups.get(e.get("occurrence_id"))=="offer" for e in gt)
    result["uplink_retry_or_error"]=sum(e["event"]=="uplink_result" and e.get("reason")!="FORWARDED_CONFIRMED"
                                        and groups.get(e.get("occurrence_id"))=="offer" for e in gt)
    result["sink_duplicates"]=sum(e["event"]=="server_commit"
                                  and ((e.get("reason")=="ACCEPTED" and e.get("sink_inserted") is False) or e.get("reason")=="SINK_DUPLICATE")
                                  for e in st)

    mqtt_topic="experiment/gw_01/raw" if config["model"]=="m0" else "gateway/forward"
    result["mqtt_publish_bytes_reconstructed"]=sum(1+(1 if size+len(mqtt_topic)+4<128 else 2)+size+len(mqtt_topic)+4
                                                    for size in unique_frames.values())
    inbox={(d,mid): (line,state) for d,mid,line,state in obj(path/"inbox.json",[])}
    influx=load_influx(path/"influx.csv")
    content_issues=[]
    persisted=set()
    for (device,mid),points in influx.items():
        if mid not in eligible:
            content_issues.append(f"{device}/{mid}: unexpected UUID")
            continue
        expected=json.loads(bytes.fromhex(eligible[mid]["raw_hex"]))
        field_counts=C.Counter(point["_field"] for point,_ in points)
        if field_counts!=C.Counter([*expected["measurements"],"source_message_id","source_timestamp","processed_at"]):
            content_issues.append(mid+": field set/count")
        for point,dtype in points:
            name=point["_field"]
            val=point["_value"]
            if device!=expected["device_id"] or datetime.fromisoformat(point["_time"])!=datetime.fromisoformat(expected["timestamp"]):
                content_issues.append(mid+": point identity/time")
            if name=="source_message_id" and val!=expected["message_id"]: content_issues.append(mid+": source UUID")
            if name=="source_timestamp" and val!=expected["timestamp"]: content_issues.append(mid+": source time")
            if name in expected["measurements"]:
                precision="long" if REGISTRY[name]=="integer" else "double"
                if dtype!=precision or Decimal(val)!=Decimal(str(expected["measurements"][name])):
                    content_issues.append(mid+": "+name)
        if inbox.get((device,mid),("",0))[1]!=1:
            content_issues.append(mid+": Inbox not delivered")
        persisted.add(mid)
    done={e["application_id"]:e for e in st if e["event"]=="influx_http_success"}
    stored_offer=set(oracle)&persisted
    accepted_ids={e["application_id"] for e in accepts if e.get("application_id")}
    unresolved=sorted(accepted_ids-persisted)
    result.update(influx_all=len(persisted),influx_unique=len(stored_offer),
                  invalid_stored=sum(mid not in eligible for _,mid in influx),
                  inbox_delivered=sum(state==1 for _,state in inbox.values()),
                  quarantined=sum(state==-1 for _,state in inbox.values()),
                  content_issues=sorted(set(content_issues)),unresolved_accepted=unresolved,
                  intended_valid_stored_ratio=divide(len(stored_offer),len(oracle)),
                  offered_delivery_ratio=divide(len(stored_offer),len(measurement)),
                  delivered_per_application_accepted=divide(len(stored_offer&accepted_ids),len(accepts)),
                  goodput_per_s=divide(sum(start<=e["utc_ns"]<actual_end for mid,e in done.items() if mid in eligible),duration)
                      if st else None)
    buckets=C.defaultdict(C.Counter)
    raw_path=path/"ip-headers.csv"
    if raw_path.is_file():
        with raw_path.open() as f:
            for r in csv.DictReader(f):
                stamp=int(r["epoch_ns"])
                if phases.get("outage_start",10**30)<=stamp<phases.get("outage_end",0):
                    sub="outage"
                elif start<=stamp<actual_end:
                    sub="offer"
                elif stamp<start-timing["warm_s"]*NS:
                    sub="idle"
                else:
                    sub="warmup" if stamp<start else "drain"
                for label in ("all",sub):
                    b=buckets[(label,r["direction"])]
                    b["packets"]+=1
                    for k in ("ip_bytes","ip_header_bytes","tcp_header_bytes","tcp_payload_bytes","duplicate_seq_bytes"):
                        b[k]+=int(r[k])
                    b["syn_packets"]+=bool(int(r["flags"])&2)
    capture=(path/"capture.txt").read_text() if (path/"capture.txt").is_file() else ""
    def capture_count(pattern):
        m=re.search(pattern,capture)
        return int(m[1]) if m else None
    captured=capture_count(r"(\d+) packets captured")
    drops=capture_count(r"(\d+) packets dropped by kernel")
    parse_count=sum(b["packets"] for (p,d),b in buckets.items() if p=="all")
    valid_capture=captured is not None and drops==0 and captured==parse_count and len([1 for p,d in buckets if p=="all"])==2
    offer_ip=sum(b["ip_bytes"] for (p,d),b in buckets.items() if p in ("outage","offer"))
    result.update(network_valid=valid_capture,packets_captured=captured,packets_parsed=parse_count,capture_drops=drops,
                  traffic=[dict(phase=p,direction=d,**b) for (p,d),b in buckets.items()],
                  ip_offer_bytes=offer_ip if valid_capture else None,
                  ip_all_bytes=sum(b["ip_bytes"] for (p,d),b in buckets.items() if p=="all") if valid_capture else None,
                  ip_per_offered=divide(offer_ip,len(measurement)) if valid_capture else None,
                  ip_per_unique=divide(offer_ip,len(stored_offer)) if valid_capture else None)
    timings=C.defaultdict(list)
    for e in measurement:
        start_pub=e["monotonic_ns"]
        if e["source_id"] in confirmed:
            timings["publisher_to_broker_puback"].append((confirmed[e["source_id"]]["monotonic_ns"]-start_pub)/1e6)
    for mid in stored_offer:
        e=oracle[mid]
        gateway=pairs.get(e["source_id"])
        if gateway and mid in done:
            timings["gateway_receive_to_influx"].append((done[mid]["utc_ns"]-gateway["arrival_utc_ns"])/1e6)
            timings["controlled_publish_to_influx"].append((done[mid]["utc_ns"]-e["utc_ns"])/1e6)
    for seq,begin_stage,end_stage,key,label in [
       (gt,"ingress_dequeue","ingress_dequeue","occurrence_id","queue"),
       (gt,"gateway_receive","ingress_enqueue","occurrence_id","gateway_receive_to_enqueue"),
       (gt,"quota_start","quota_end","occurrence_id","gateway_quota"),
       (gt,"validation_start","validation_end","occurrence_id","gateway_validation"),
       (gt,"outbox_commit_start","outbox_commit","occurrence_id","outbox_commit"),
       (gt,"raw_spool_commit_start","raw_spool_commit","occurrence_id","raw_spool_commit"),
       (gt,"forward_attempt","uplink_result","uplink_digest","uplink_puback"),
       (gt,"uplink_result","forward_cleanup_commit","uplink_digest","forward_cleanup"),
       (st,"validation_start","validation_end","occurrence_id","server_validation"),
       (st,"quota_start","quota_end","occurrence_id","server_quota"),
       (st,"raw_server_receive","server_decision","occurrence_id","raw_server_receive_to_decision"),
       (st,"raw_server_receive","server_commit","occurrence_id","raw_server_receive_to_commit"),
       (st,"server_receive","server_commit","uplink_digest","server_receive_to_commit"),
       (st,"server_commit_start","server_commit","uplink_digest","server_commit"),
       (st,"influx_write_attempt","influx_http_success","application_id","influx_write"),
       (st,"influx_http_success","inbox_delivered_commit","application_id","inbox_delivered_commit")]:
        pending={}
        for e in seq:
            ident=e.get(key)
            if e["event"]==end_stage and label=="queue":
                g=by_occ_id.get(ident)
                if g and groups.get(ident)=="offer":
                    timings[label].append((e["monotonic_ns"]-g["arrival_monotonic_ns"])/1e6)
                continue
            if ident is None: continue
            if e["event"]==begin_stage:
                pending[ident]=e
            elif e["event"]==end_stage and ident in pending:
                a=pending.pop(ident)
                if label in ("uplink_puback","forward_cleanup") and ((e if label=="uplink_puback" else a).get("reason")!="FORWARDED_CONFIRMED"):
                    continue
                if a.get("pid")==e.get("pid") and a.get("boot_id")==e.get("boot_id") and start<=a["utc_ns"]<actual_end:
                    timings[label].append((e["monotonic_ns"]-a["monotonic_ns"])/1e6)
    active_attempt={}
    worker_intervals=[]
    for e in gt:
        digest=e.get("uplink_digest")
        if e["event"]=="forward_attempt":
            active_attempt[digest]=e
        elif e["event"] in ("forward_cleanup_commit","uplink_result") and digest in active_attempt:
            # Prefer durable completion. Timeout/failure releases the worker at result.
            if e["event"]=="uplink_result" and e.get("reason")=="FORWARDED_CONFIRMED":
                continue
            attempt=active_attempt.pop(digest)
            if attempt["boot_id"]==e["boot_id"] and attempt["pid"]==e["pid"]:
                worker_intervals.append((attempt["monotonic_ns"],e["monotonic_ns"]))
    overlap=[]
    for e in gt:
        identity=e.get("occurrence_id")
        if e["event"]=="ingress_dequeue" and groups.get(identity)=="offer":
            receive=by_occ_id[identity]["arrival_monotonic_ns"]
            dequeue=e["monotonic_ns"]
            shared=sum(max(0,min(b,dequeue)-max(a,receive)) for a,b in worker_intervals)
            overlap.append((shared/1e6,(dequeue-receive)/1e6))
    result["queue_during_forward"]={"observations":len(overlap),
       "nonzero_overlap":sum(a>0 for a,b in overlap),"overlap_ms":sum(a for a,b in overlap),
       "total_queue_ms":sum(b for a,b in overlap),
       "p95_overlapped_ms":pct([a for a,b in overlap])["p95"]}
    commits={e.get("occurrence_id"):e for e in gt if e["event"] in ("outbox_commit","raw_spool_commit")}
    for e in frames:
        a=commits.pop(e.get("occurrence_id"),None)
        if a and a["boot_id"]==e["boot_id"]:
            timings["commit_to_first_forward"].append((e["monotonic_ns"]-a["monotonic_ns"])/1e6)
    clocks=[]
    for name in ["before","during","after"]:
        files=[path/f"clock-{host}-{name}.txt" for host in ("pi","ubuntu")]
        bounds=[clock_uncertainty(f) for f in files if f.is_file()]
        if len(bounds)==2 and all(x is not None for x in bounds): clocks.append(sum(bounds))
    result.update(latency={k:pct(v) for k,v in timings.items()},crosshost_bound_ms=max(clocks) if len(clocks)==3 else None,
                  crosshost_samples=len(timings["gateway_receive_to_influx"]),
                  intended_valid_without_latency=len(stored_offer)-len(timings["gateway_receive_to_influx"]))
    pi=lines(path/"pi-samples.jsonl"); server=lines(path/"server-samples.jsonl")
    resources=cpu_samples(pi,"pi",start,actual_end)+cpu_samples(server,"ubuntu",start,actual_end)
    result.update(resources=resources,
        pi_memory_peak=max((x["cgroup_memory"] for x in pi),default=0),
        pi_temp_max_c=max((x["temp_milli"]/1000 for x in pi),default=None),
        outbox_peak=max((x["experiment"].get("outbox",{}).get("pending",0) for x in pi),default=0),
        outbox_peak_bytes=max((x["experiment"].get("outbox",{}).get("pending_payload_bytes",0) for x in pi),default=0),
        outbox_db_peak_bytes=max((x["experiment"].get("outbox",{}).get("database_bytes",0) for x in pi),default=0),
        outbox_wal_peak_bytes=max((x["experiment"].get("outbox",{}).get("wal_bytes",0) for x in pi),default=0),
        ingress_peak_slots=max((e.get("queued_messages",0) for e in gt),default=0),
        ingress_peak_bytes=max((e.get("queued_bytes",0) for e in gt),default=0),
        pi_ram_min_kib=min((e["available_kib"] for e in pi),default=None),
        outbox_final=obj(path/"gateway-final.json",{}).get("outbox",{}).get("pending"),
        trace_faults={p.name:obj(p,{}) for p in path.glob("*status.json")})
    result["ingress_timeseries"]=[
        dict(utc_ns=x["utc_ns"],monotonic_ns=x["monotonic_ns"],
             slots=x["queued_messages"],bytes=x["queued_bytes"])
        for x in gt if config["group"]=="burst" and x["event"] in ("ingress_enqueue","ingress_dequeue")
        and start<=x["utc_ns"]<actual_end
    ]
    result["burst_pending_timeseries"]=[
        dict(utc_ns=x["utc_ns"],pending=x["experiment"].get("outbox",{}).get("pending"),
             pending_bytes=x["experiment"].get("outbox",{}).get("pending_payload_bytes"))
        for x in pi if config["group"]=="burst" and start<=x["utc_ns"]<actual_end
    ]
    result["inbox_pending_peak"]=max((x.get("state",{}).get("pending_rows",0) for x in server if x.get("state")),default=None)
    result["inbox_pending_bytes_peak"]=max((x.get("state",{}).get("pending_bytes",0) for x in server if x.get("state")),default=None)
    result["inbox_database_bytes_peak"]=max((x.get("state",{}).get("database_bytes",0) for x in server if x.get("state")),default=None)
    result["inbox_wal_bytes_peak"]=max((x.get("state",{}).get("wal_bytes",0) for x in server if x.get("state")),default=None)
    result["outage_samples"]=[dict(utc_ns=x["utc_ns"],pending=x["experiment"].get("outbox",{}).get("pending"),
                                   pending_bytes=x["experiment"].get("outbox",{}).get("pending_payload_bytes"))
                              for x in pi if "outage_start" in phases]
    if "outage_start" in phases:
        affected={e["source_id"] for e in measurement if phases["outage_start"]<=e["utc_ns"]<phases.get("outage_end",10**30)}
        affected_by_phase={e["occurrence_id"] for e in gt if e["event"]=="gateway_receive" and
                           phases["outage_start"]<=e["arrival_utc_ns"]<phases.get("outage_end",10**30)}
        recover=[e for e in gt if e["event"]=="forward_cleanup_commit" and
                 (e.get("occurrence_id") in affected_by_phase or incoming.get(e.get("occurrence_id")) in affected)]
        for x in recover:
            assert x["utc_ns"]>=phases.get("outage_start",0)
        recovery_base=phases.get("outage_end")
        ready_samples=[x["utc_ns"] for x in pi if recovery_base is not None and x["utc_ns"]>=recovery_base and
                       x["experiment"].get("health",{}).get("server",{}).get("ready")]
        result.update(gateway_uplink_ready_sample_ms=(min(ready_samples)-recovery_base)/1e6 if ready_samples else None,
                      outage_offered=len(affected),outage_start_ns=phases["outage_start"],outage_end_ns=phases.get("outage_end"),
                      first_recovered_ms=divide(min((e["utc_ns"] for e in recover),default=0)-phases.get("outage_end",0),1e6) if recover else None,
                      last_affected_cleanup_ms=divide(max((e["utc_ns"] for e in recover),default=0)-phases.get("outage_end",0),1e6) if recover else None,
                      recovered_cross_pid=sum(e.get("pid")!=by_occ_id[e["occurrence_id"]].get("pid")
                            for e in recover if e["occurrence_id"] in by_occ_id))
    return result
