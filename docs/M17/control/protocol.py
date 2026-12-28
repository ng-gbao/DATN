"""Verify each occurrence, application outcome and release ledger before pooling."""
import csv
import hashlib
import json
from collections import Counter, defaultdict, deque
from pathlib import Path
from statistics import median

from analyze import lines, obj
from verify_run import REASONS


def events(path,name):
    return lines(path/(name+".jsonl"))


def select(items,kind):
    return [x for x in items if x["event"]==kind]


def match(a,b):
    left,right=[select(events(p,"publisher"),"source_attempt") for p in (a,b)]
    assert len(left)==len(right)
    normalized=[]
    def key(row):
        raw=bytes.fromhex(row["raw_hex"])
        try:
            packet=json.loads(raw)
            packet.pop("timestamp")
            content=json.dumps(packet,sort_keys=True).encode()
        except (UnicodeError,ValueError):
            content=raw
        return [row["device"],row["offset_s"],row["phase"],row["category"],len(raw),
                hashlib.sha256(content).hexdigest()]
    for x,y in zip(left,right,strict=True):
        assert key(x)==key(y)
        normalized.append(key(x))
    digest=hashlib.sha256(json.dumps(normalized).encode()).hexdigest()
    return dict(paired_rows=len(normalized),fixture_hash=digest)


def report_capture(e,attempts,source,gt,st):
    config=obj(e/'config.json')
    schedule=select(events(e,'publisher'),'schedule_start')[0]
    start=schedule['utc_ns']+schedule['scheduled_monotonic_ns']-schedule['monotonic_ns']+schedule['warm_s']*10**9
    end=start+schedule['offer_s']*10**9
    stop=max(max(x['utc_ns'] for x in select(gt,'forward_cleanup_commit')),
             max(x['utc_ns'] for x in select(st,'inbox_delivered_commit')))
    settled=next(x['utc_ns'] for x in events(e,'phases') if x['event']=='drain_settled')
    assert stop<settled
    with (e/'ip-headers.csv').open() as src:
        packets=list(csv.DictReader(src))
    windows=dict(all=(0,10**30),offer=(start,end),work=(start,stop+1),
                 warm=(start-int(config['warm'])*10**9,start))
    traffic={}
    for label,(lower,upper) in windows.items():
        traffic[label]={k:sum(int(p[k]) for p in packets if lower<=int(p['epoch_ns'])<upper)
                        for k in ('ip_bytes','ip_header_bytes','tcp_header_bytes','tcp_payload_bytes','duplicate_seq_bytes')}
        for direction in ['up','down']:
            traffic[label][direction]=sum(int(p['ip_bytes']) for p in packets
                if p['direction']==direction and lower<=int(p['epoch_ns'])<upper)
        t=traffic[label]
        assert t['ip_bytes']==t['up']+t['down']==t['ip_header_bytes']+t['tcp_header_bytes']+t['tcp_payload_bytes']
    offer=[x for x in attempts if x['phase']=='offer']
    sent=[x for x in select(gt,'forward_attempt') if source[x['occurrence_id']]['phase']=='offer']
    activity=dict(offer_source=sum(x['bytes'] for x in offer),
                  body=sum(source[x['occurrence_id']]['bytes'] for x in sent),
                  upload=sum(x['bytes'] for x in sent),
                  forwarded=len(sent),warm_start_ns=windows['warm'][0],offer_start_ns=start,offer_end_ns=end,
                  completion_ns=stop,capture_last_packet_ns=max(int(p['epoch_ns']) for p in packets))
    (e/'cost.json').write_text(json.dumps(dict(activity=activity,traffic=traffic),indent=2))
    return True


def certify(e):
    cfg=obj(e/"config.json")
    gt=events(e,"gateway-trace")
    st=events(e,"server-trace")
    pub=events(e,"publisher")
    attempts=select(pub,"source_attempt")
    attempts_by_digest=defaultdict(deque)
    oracle=Counter()
    for x in attempts:
        attempts_by_digest[x["raw_digest"]].append(x)
        if x["category"]=="valid":
            oracle[x["application_id"]]+=1
    received=select(gt,"gateway_receive")
    assert len(attempts)==len(received)==sum(int(cfg[k]) for k in ("warm","offer"))*int(cfg["devices"])*int(cfg["rate"])
    assert len({x["occurrence_id"] for x in received})==len(received)
    source={x["occurrence_id"]:attempts_by_digest[x["raw_digest"]].popleft() for x in received}
    assert all(not q for q in attempts_by_digest.values())
    assert all(x["qos"]==1 and not x["retain"] and not x["dup"] for x in received)
    raw=cfg["model"]=="m0"
    decisions=select(st,"server_decision") if raw else select(gt,"application_decision")
    assert Counter(x["occurrence_id"] for x in decisions)==Counter(source.keys())
    reasons=Counter()
    for d in decisions:
        item=source[d["occurrence_id"]]
        assert d["reason"]==REASONS.get(item["category"],"ACCEPTED")
        if d["reason"]=="ACCEPTED":
            assert d["application_id"]==item["application_id"]
        if item['phase']=='offer':
            reasons[d['reason']]+=1
    valid={k:v for k,v in source.items() if v["category"]=="valid"}
    assert len({v["application_id"] for v in valid.values()})==len(valid)
    planned=Counter((source if raw else valid).keys())
    sends=select(gt,"forward_attempt")
    for cohort in (sends,select(gt,"forward_cleanup_commit"),select(gt,"uplink_result")):
        assert Counter(x["occurrence_id"] for x in cohort)==planned
    assert all(x["reason"]=="FORWARDED_CONFIRMED" for x in select(gt,"uplink_result"))
    assert Counter(x["application_id"] for x in select(st,"inbox_delivered_commit"))==oracle
    assert Counter(x["application_id"] for x in select(st,"influx_http_success"))==oracle
    assert Counter(row[1] for row in obj(e/"inbox.json") if row[-1]==1)==oracle
    assert obj(e/"gateway-preserved-pending.json")["pending"]==0
    app_commits=select(st,"server_commit")
    assert Counter(x["application_id"] for x in app_commits if x["reason"]=="ACCEPTED")==oracle
    if raw:
        expected=Counter(x["uplink_digest"] for x in select(gt,"raw_spool_commit"))
        actual=Counter(x["uplink_digest"] for x in select(st,"raw_server_receive"))
        assert len(obj(e/"occurrence-ledger.json"))==sum(planned.values())
    else:
        expected=Counter(x["uplink_digest"] for x in select(gt,"outbox_commit"))
        actual=Counter(x["uplink_digest"] for x in app_commits)
    assert expected==actual==Counter(x["uplink_digest"] for x in sends)
    assert sum(actual.values())==len(planned)
    if cfg["group"]=="composition":
        assert not any(x.get("retransmit") for x in decisions)
        assert all(x["bytes"]>24+len(bytes.fromhex(source[x["occurrence_id"]]["raw_hex"])) for x in sends)
        assert reasons["ACCEPTED"]==(60 if cfg["scenario"]=="noisy" else 120)
    else:
        assert reasons=={"ACCEPTED":600}
        from mechanism import cycles
        report=cycles(e)
        assert report['eligible'] >= 100 and report['longest'] >= 100
        assert report['events_per_second']['publish']>0 and not report['events_per_second'].get('retry')
    assert not select(gt,"ingress_drop")
    assert len(select(st,'influx_write_attempt'))==len(valid)
    assert len(select(st,'server_subscriber_ack'))==len(sends)
    assert all(x.get("dropped")==0 and x.get("errors")==0 for x in (
        obj(e/(name+'-trace.status.json')) for name in ['gateway','server']))
    assert not any(v for k,v in reasons.items() if 'RATE_LIMIT' in k)
    assert report_capture(e,attempts,source,gt,st)
    for file in ("pi-samples","vm-accounting"):
        entries=events(e,file)
        assert entries
        assert all("accounting" in x for x in entries) if file=="pi-samples" else all("cpu" in x for x in entries)
    return dict(issued=len(source),accepted=len(valid),accepted_offer=reasons["ACCEPTED"],
                forwarded=len(sends),pending=0,reasons_offer=dict(reasons),stored_including_warm=len(oracle),
                oracle_run=match(e,e)["fixture_hash"])
