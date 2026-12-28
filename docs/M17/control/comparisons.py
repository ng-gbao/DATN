"""Independent paired oracle, wire-size checks, deadline reconstruction and CPU boundaries."""
import hashlib
import json
import math
from collections import Counter,defaultdict,deque
from statistics import mean,median
from pathlib import Path
import sys

from analyze import obj,lines
from protocol import events,select,match
from mechanism import quantiles, NS, MS

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"Gateway/src"))
from gateway.raw_envelope import Arrival, encode


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def cohort(e):
    attempts=select(events(e,'publisher'),'source_attempt')
    puback=select(events(e,'publisher'),'source_puback')
    assert Counter(r['source_id'] for r in puback)==Counter(r['source_id'] for r in attempts)
    gt=events(e,'gateway-trace')
    st=events(e,'server-trace')
    received=select(gt,'gateway_receive')
    assert [x['raw_digest'] for x in attempts]==[x['raw_digest'] for x in received]
    src={r['occurrence_id']:x for x,r in zip(attempts,received,strict=True)}
    frames=select(gt,'forward_attempt')
    confirms=select(gt,'uplink_result')
    assert len(frames)==len(confirms)
    assert [x['occurrence_id'] for x in frames]==[x['occurrence_id'] for x in confirms]
    status=obj(e/'gateway-preserved-pending.json')
    assert status['integrity']=='ok' and not status['pending']
    assert not select(gt,"ingress_drop")
    assert len({x['session'] for x in received})==1
    assert all(not x['dup'] and not x['retain'] for x in received)
    assert all(x['status']==204 for x in select(st,'influx_http_success'))
    assert len({(device,mid) for device,mid,line,delivered in obj(e/'inbox.json')})==len(obj(e/'inbox.json'))
    assert not any(x.get('retransmit') for x in select(st,'server_decision'))
    assert Counter(x['uplink_digest'] for x in select(gt,"forward_attempt"))==Counter(
        x["uplink_digest"] for x in st if x["event"] in ("raw_server_receive","server_receive"))
    for label in ('gateway','server'):
        audit=obj(e/(label+'-trace.status.json'))
        assert audit["bytes"]==(e/(label+"-trace.jsonl")).stat().st_size
        assert audit["errors"]==audit["dropped"]==0
    if obj(e/'config.json')['group']!='composition':
        return {}
    # Rebuild the DRW portion from trace metadata. The 24-byte UTC field is
    # generated at admission. No TLS decryption or primary-decision changes.
    by_id={x['occurrence_id']:x for x in frames}
    raw=e.name[4]=='0'
    decisions=select(st,'server_decision') if raw else select(gt,'application_decision')
    admitted={x['occurrence_id'] for x in decisions if x['reason']=='ACCEPTED'}
    shared=[]
    refused_bytes=0
    for seq,row in enumerate(received):
        oid=row['occurrence_id']
        msg=src[oid]
        assert (oid in by_id)==(raw or oid in admitted)
        payload=bytes.fromhex(msg['raw_hex'])
        assert hashlib.sha256(payload).hexdigest()==row['raw_digest']
        arrival=Arrival(row['run_id'],"gw_01",oid,row['topic'],row['qos'],row["retain"],row["dup"],
                        row["mid"],row["session"],row["boot_id"].replace("-",""),
                        row["arrival_utc_ns"],row["arrival_monotonic_ns"])
        size=24+len(encode(arrival,payload))
        if oid in by_id:
            assert size==by_id[oid]['bytes']
        if msg['phase']!='offer':
            continue
        if oid not in admitted:
            refused_bytes+=size
            continue
        fields=json.loads(payload)
        assert fields['message_id']==msg['application_id']
        fields.pop('timestamp')
        # Retain actual origin, message ID and occurrence position in the
        # private comparison. Fold only volatile transport and clock values.
        stable=[seq,msg['device'],row['topic'],row['qos'],row['retain'],row['dup'],
                fields,len(payload),size]
        shared.append((size,digest(json.dumps(stable,sort_keys=True).encode())))
    return dict(shared=shared,excluded_wire_B=refused_bytes,
                stored_digest=digest(json.dumps(shared).encode()),forwarded_occurrences=len(frames))


def compare(first,second):
    left,right=cohort(first),cohort(second)
    info=match(first,second)
    origin=first
    if left:
        if first.name.split('-')[1]=='m1':
            left,right=right,left
            origin=second
        assert left['shared']==right['shared'] and left['excluded_wire_B']==right['excluded_wire_B']
        count=len(left['shared'])
        digest0=left['stored_digest']
        common_bytes=sum(size for size,_ in left['shared'])
        delta=left['excluded_wire_B']
    else:
        def forwarded(e):
            return [(x['device'],x['application_id'],x["offset_s"],len(bytes.fromhex(x["raw_hex"]))) for x in
                    select(events(e,'publisher'),'source_attempt') if x["phase"]=='offer']
        assert forwarded(first)==forwarded(second)
        count=600
        digest0=info['fixture_hash']
        common_bytes=delta=None
    return dict(shared_accepted=count,normalized_hash=digest0,common_control_bytes=common_bytes,
                rejected_control_bytes=delta)


def boundaries(e):
    result=obj(e/'cost.json')
    a=result["activity"]
    lo=a['offer_start_ns']
    hi=a['completion_ns']
    fixed=a["offer_end_ns"]
    packets=list(__import__('csv').DictReader((e/'ip-headers.csv').open()))
    bound=round(obj(e/"verification.json")['clock_bound_ms']*1e6)
    lower=hi-bound
    upper=hi+bound
    assert lower>lo
    # Same Pi origin. The completion bound applies only to the cross-host marker.
    lower=max(lower, max(x['utc_ns'] for x in select(events(e,'gateway-trace'),'forward_cleanup_commit')))
    assert upper<next(x['utc_ns'] for x in events(e,"phases") if x["event"]=="drain_settled")
    assert all(p['direction'] in ('up','down') for p in packets)
    def ip(start,stop):
        return sum(int(p['ip_bytes']) for p in packets if start<=int(p['epoch_ns'])<stop)
    return dict(run=e.name,issue_start_B=ip(lo,lo+bound),
                offer_tail_B=ip(fixed-bound,fixed),after_offer_B=ip(fixed,fixed+bound),
                min_work_B=ip(lo,lower+1),max_work_B=ip(lo,upper+1),
                early_completion_B=ip(hi+1,fixed),drain_B=ip(fixed,hi+1),
                drain_s=max(hi-fixed,0)/1e9,work_after_warm_B=ip(a['warm_start_ns'],hi+1),
                capture_settled_s=(next(x['utc_ns'] for x in events(e,'phases') if x['event']=='drain_settled')-hi)/1e9)


def pacing(e):
    cfg=obj(e/"config.json")
    gt=events(e,'gateway-trace')
    start=select(events(e,'publisher'),'schedule_start')[0]
    lo=start['scheduled_monotonic_ns']+start['warm_s']*NS
    hi=lo+start['offer_s']*NS
    def span(v):
        return lo<=v<hi
    tries=select(gt,'forward_attempt')
    obs=select(gt,'transport_observation')
    cleanup=select(gt,'forward_cleanup_commit')
    results=select(gt,'uplink_result')
    n=len(obs)
    assert len(tries)==len(cleanup)==len(results)==n==750
    assert len(set(x['mid'] for x in obs))==n
    assert all('old_wait_ns' not in x and x['puback_ns'] for x in obs)
    assert len({(x['pid'],x['boot_id']) for x in tries})==1
    assert all(x['retry_index']==0 for x in tries)
    for x,y,z,w in zip(tries,obs,cleanup,results,strict=True):
        assert x["occurrence_id"]==y["occurrence_id"]==z["occurrence_id"]==w["occurrence_id"]
        assert x['dispatch_ns']<=y['publish_ns']<=y['puback_ns']<=w['monotonic_ns']<=z['cleanup_ns']<=z['monotonic_ns']
    def count(rows,k):
        return sum(span(x[k]) for x in rows)
    scheduled=select(gt,'publish_start')
    m2=cfg["experiment_variant"]=="M2"
    assert len(scheduled)==(n if m2 else 0)
    gap=[]
    for i,p in enumerate(tries):
        record=obs[i]
        if m2:
            assert scheduled[i]['occurrence_id']==p['occurrence_id']
            origin=scheduled[i]['attempt_start_monotonic_ns']
        else:
            origin=results[i]['monotonic_ns']
        offset=record['next_due_ns']-origin-NS//10
        if m2:
            assert abs(offset)<=1
        else:
            assert 0<=offset<=cleanup[i]['cleanup_ns']-origin
        if i:
            assert p["prior_due_ns"]==obs[i-1]["next_due_ns"]
        if not i or not (span(p['dispatch_ns']) and span(tries[i-1]['dispatch_ns'])):
            continue
        if not (span(record['publish_ns']) and span(obs[i-1]['publish_ns'])):
            continue
        if not cleanup[i-1]['depth_after']:
            continue
        gap.append((p['dispatch_ns']-obs[i-1]['next_due_ns'])/MS)
    accepted=sum(span(v["monotonic_ns"]) for v in select(gt,"outbox_commit"))
    assert min(gap)>=-1e-6
    report=obj(e/"cycles.json")
    attempts=count(tries,'dispatch_ns')
    sent=count(obs,'publish_ns')
    success=count(results,'monotonic_ns')
    commits=count(cleanup,'monotonic_ns')
    assert sum(report['excluded'].values())+report['eligible']==attempts-1
    samples=events(e,'pi-samples')
    stable=[x for x in samples if span(x["monotonic_ns"])]
    assert len(stable)>=50
    compute=lambda ns: (ns-lo)/NS
    return dict(run=e.name,attempts=attempts,actual_publish=sent,confirmed=success,
                PUBACK_observed=count(obs,'puback_ns'),cleaned=commits,retry=0,isolated_acks=n,
                attempts_per_s=attempts/60,confirmed_per_s=success/60,publish_per_s=sent/60,
                eligible=report['eligible'],longest=report['longest'],excluded=sum(report['excluded'].values()),
                guard_samples=len(stable),next_due_checked=n-1,
                new_commits=accepted,over_cap_wait=sum(x['puback_ns']-x['publish_ns']>NS//10 for x in obs if span(x['publish_ns'])),
                busy_after_due=sum(c["monotonic_ns"]>o['next_due_ns'] for o,c in zip(obs,cleanup)
                                    if span(o["publish_ns"])),
                ack_waited_outside=sum(not span(x["puback_ns"]) for x in obs if span(x["publish_ns"])),
                last_success_s=compute(results[-1]["monotonic_ns"]))
