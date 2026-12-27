"""Independent M12 reconciliation, pacing evidence and matched-run metrics."""
from collections import Counter
from pathlib import Path
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import sqlite3
import sys
from analyze import analyze, lines, obj, load_influx, pct, REGISTRY

root=Path('../DATN-evidence/M15-Lite/live99').resolve()
historical=root.parent/'m11-finalization-20261217T180004Z/evidence/attempts/sweep-two-1-m1/attempt-03'

def events(rows,name,reason=None):
    return [x for x in rows if x['event']==name and (reason is None or x.get('reason')==reason)]

def reconcile(e):
    pub=lines(e/'publisher.jsonl'); gt=lines(e/'gateway-trace.jsonl'); st=lines(e/'server-trace.jsonl')
    attempts=events(pub,'source_attempt'); accepted=events(gt,'application_decision','ACCEPTED'); oracle=Counter(x['application_id'] for x in accepted)
    issues=[]; stages={}
    def need(ok,issue):
        if not ok: issues.append(issue)
    def stage(name,rows,key='application_id',expected=oracle):
        actual=Counter(x.get(key) for x in rows)
        stages[name]=dict(total=sum(actual.values()),unique=len(actual),missing=list((expected-actual).elements()),extra=list((actual-expected).elements()))
        need(actual==expected,name)
    source={x['application_id']:x for x in attempts}
    need(len(source)==len(attempts),'unique publisher UUIDs')
    need(Counter(source.keys())==oracle,'every source UUID accepted exactly once')
    need(all(hashlib.sha256(bytes.fromhex(x['raw_hex'])).hexdigest()==x['raw_digest'] for x in attempts),'publisher digests')
    occurrence=Counter(x['source_id'] for x in attempts)
    stage('puback',events(pub,'source_puback'),'source_id',occurrence)
    stage('publisher_return',[x for x in events(pub,'source_return') if x['rc']==0],'source_id',occurrence)
    stage('gateway_receive',events(gt,'gateway_receive'),'raw_digest',Counter(x['raw_digest'] for x in attempts))
    for name,rows in [('durable_commit',events(gt,'outbox_commit')),('forward_confirmed',events(gt,'uplink_result','FORWARDED_CONFIRMED')),('forward_cleanup',events(gt,'forward_cleanup_commit')),('consumer_commit',events(st,'server_commit','ACCEPTED')),('influx_http_success',events(st,'influx_http_success')),('inbox_delivery',events(st,'inbox_delivered_commit'))]:
        stage(name,rows)
    need(all(v==1 and k in source for k,v in oracle.items()),'accepted UUID identity or duplicate')
    duplicate_transport=[x for x in events(st,'server_commit') if x.get('reason')!='ACCEPTED']
    need(all(x.get('reason')=='SINK_DUPLICATE' and x.get('application_id') in oracle for x in duplicate_transport),'unexpected consumer decisions')
    commits={x['application_id']:x['uplink_digest'] for x in events(gt,'outbox_commit')}
    for x in events(gt,'uplink_result','FORWARDED_CONFIRMED')+events(st,'server_commit','ACCEPTED'):
        need(commits.get(x['application_id'])==x['uplink_digest'],'uplink digest '+x['application_id'])
    inbox=obj(e/'inbox.json',[]); stage('inbox_rows',[dict(application_id=x[1]) for x in inbox if x[3]==1]); need(len(inbox)==len(oracle),'extra Inbox rows')
    influx=load_influx(e/'influx.csv'); typed=[]
    for (device,mid),points in influx.items():
        if mid not in oracle or mid not in source:
            issues.append('unexpected Influx UUID '+mid); continue
        p=json.loads(bytes.fromhex(source[mid]['raw_hex'])); good=Counter(x['_field'] for x,_ in points)==Counter([*p['measurements'],'source_message_id','source_timestamp','processed_at'])
        for point,typ in points:
            key=point['_field']; value=point['_value']
            good &= device==p['device_id'] and point['_measurement']=='telemetry' and datetime.fromisoformat(point['_time'])==datetime.fromisoformat(p['timestamp'])
            if key in p['measurements']:
                good &= typ==('long' if REGISTRY[key]=='integer' else 'double') and Decimal(value)==Decimal(str(p['measurements'][key]))
            elif key=='source_message_id': good &= typ=='string' and value==mid
            elif key=='source_timestamp': good &= typ=='string' and value==p['timestamp']
            elif key=='processed_at': good &= typ=='string' and bool(datetime.fromisoformat(value))
        need(good,'typed Influx '+mid)
        if good: typed.append(dict(application_id=mid))
    stage('typed_influx',typed)
    for device,mid,line,delivered in inbox:
        if mid not in source or mid not in oracle: continue
        p=json.loads(bytes.fromhex(source[mid]['raw_hex'])); tags,rest=line.split(' ',1); fields,stamp=rest.rsplit(' ',1)
        fields=dict(v.split('=',1) for v in fields.split(',')); points={x['_field']:x['_value'] for x,_ in influx.get((device,mid),[])}
        good=device==p['device_id'] and delivered==1 and f',message_id={mid}' in tags and f',device_id={device}' in tags and set(fields)==set(points)
        for k,v in fields.items():
            if k in p['measurements']: good &= Decimal(v.removesuffix('i'))==Decimal(str(p['measurements'][k])) and v.endswith('i')==(REGISTRY[k]=='integer')
            else: good &= json.loads(v)==points.get(k)
        delta=datetime.fromisoformat(p['timestamp'])-datetime.fromisoformat('1970-01-01T00:00:00+00:00')
        good &= int(stamp)==(delta.days*86400+delta.seconds)*10**9+delta.microseconds*1000
        need(good,'Inbox payload '+mid)
    gateway=obj(e/'gateway-final.json',{}); samples=lines(e/'server-samples.jsonl'); pending=gateway.get('outbox',{}).get('pending'); inbox_pending=samples[-1]['status'].get('pending') if samples else None
    need(pending==inbox_pending==0,'pending queues')
    if (e/'gateway-preserved.sqlite3').exists():
        with sqlite3.connect(f"file:{e/'gateway-preserved.sqlite3'}?mode=ro",uri=True) as db:
            need(db.execute('pragma integrity_check').fetchone()==('ok',),'Gateway DB integrity')
            need(db.execute('select count(*) from outbox').fetchone()==(0,),'Gateway DB pending')
            ids=Counter(mid for _,mid in db.execute('select device,id from replay'))
            cfg=obj(e/'config.json',{})
            if int(cfg['offer'])==900:
                ttl=obj(e/'before-publish-effective-config.json',{})['replay']['cache_ttl_seconds']
                assert ttl==600
                commits={x['application_id']:x['utc_ns'] for x in events(gt,'outbox_commit')}
                end=max(commits.values())
                before_ttl=Counter([mid for mid,stamp in commits.items() if end-stamp<ttl*10**9])
                retained=dict(db.execute('select id,expires from replay'))
                need(commits.keys()==oracle.keys() and not (ids-oracle) and not (before_ttl-ids),'Replay UUID missing inside TTL or foreign UUID')
                need(all(abs(retained[mid]-(commits[mid]/1e9+ttl))<1 for mid in ids),'Stored replay expiry vs durable timestamp')
                stages['rolling_replay']=dict(ttl_s=ttl,retained=len(ids),expired_not_retained=sum((oracle-ids).values()),required_in_ttl=len(before_ttl))
            else:
                need(ids==oracle,'Gateway replay cache')
    else: need(False,'missing Gateway DB')
    if (e/'m10-inbox.sqlite3').exists():
        with sqlite3.connect(f"file:{e/'m10-inbox.sqlite3'}?mode=ro",uri=True) as db:
            need(db.execute('pragma integrity_check').fetchone()==('ok',),'Inbox DB integrity')
            need(Counter(db.execute('select device,message,line,delivered from inbox').fetchall())==Counter(tuple(x) for x in inbox),'Inbox DB rows')
    else: need(False,'missing Inbox DB')
    return dict(status='PASS' if not issues and oracle else 'FAIL',attempted=len(attempts),accepted=len(oracle),stages=stages,gateway_pending=pending,inbox_pending=inbox_pending,consumer_transport_duplicates=len(duplicate_transport),gateway_retry_attempts=gateway.get('retry_attempts'),gateway_forward_failures=gateway.get('forward_failed'),issues=issues)


def metrics(e):
    result=analyze(e)
    cfg=obj(e/'config.json',{})
    gt=lines(e/'gateway-trace.jsonl'); pub=lines(e/'publisher.jsonl')
    starts=events(pub,'schedule_start')
    if not starts: return {'status':'no schedule','existing_analysis':result}
    start=starts[0]['scheduled_monotonic_ns']+int(cfg['warm'])*10**9; end=start+int(cfg['offer'])*10**9
    window=(end-start)/1e9
    cap=10.0; gap=1e9/cap
    by_event={k:{x['occurrence_id']:x['monotonic_ns'] for x in events(gt,k) if x.get('occurrence_id')} for k in ('ingress_dequeue','validation_start','validation_end','outbox_commit_start','outbox_commit','application_decision','forward_attempt','uplink_result','forward_cleanup_commit')}
    def intervals(a,b):
        return [(v,by_event[b][k]) for k,v in by_event[a].items() if k in by_event[b] and by_event[b][k]>=v]
    spans={k:intervals(a,b) for k,a,b in [('admission','ingress_dequeue','application_decision'),('validation','validation_start','validation_end'),('accept_transaction','outbox_commit_start','outbox_commit'),('forward_worker','forward_attempt','forward_cleanup_commit'),('ack_wait','forward_attempt','uplink_result'),('cleanup','uplink_result','forward_cleanup_commit')]}
    clip=lambda a,b:max(0,min(b,end)-max(a,start))
    occupancy={k:sum(clip(a,b) for a,b in span)/1e9 for k,span in spans.items()}
    forwards=events(gt,'forward_attempt'); cycles=[]
    for a,b in zip(forwards,forwards[1:]):
        x=a['monotonic_ns']; y=b['monotonic_ns']; ack=by_event['uplink_result'].get(a['occurrence_id']); admitted=by_event['outbox_commit'].get(b['occurrence_id'])
        if ack is None or admitted is None or not (start<=x<y<=end and admitted<=ack): continue
        cycles.append(((y-x)/1e6,(ack-x)/1e6,(y-ack)/1e6,(y-ack-gap)/1e6))
    cycle={k:pct([x[i] for x in cycles]) for i,k in enumerate(('send_to_send_ms','ack_ms','ack_to_next_send_ms','over_pacing_gap_ms'))}
    if cycles:
        cycle['mean_service_rate']=1000/(sum(x[0] for x in cycles)/len(cycles))
        cycle['mean_ack_ms']=sum(x[1] for x in cycles)/len(cycles)
        cycle['mean_residual_ms']=sum(x[3] for x in cycles)/len(cycles)
        cycle['configured_gap_ms']=gap/1e6
    receive={x['occurrence_id']:x['arrival_monotonic_ns'] for x in events(gt,'gateway_receive')}
    overlap={k:0 for k in ('ack_wait','cleanup','admission')}; queue_total=0
    for oid,t in by_event['ingress_dequeue'].items():
        a=receive.get(oid,t)
        if not start<=a<end: continue
        queue_total+=t-a
        for k in overlap:
            overlap[k]+=sum(max(0,min(t,b)-max(a,c)) for c,b in spans[k])
    offer_ids={x['application_id'] for x in events(pub,'source_attempt') if x['phase']=='offer'}
    first_forward={}
    for event in events(gt,'forward_attempt'):
        first_forward.setdefault(event['occurrence_id'],event['monotonic_ns'])
    offer_tails=[]
    for x in events(gt,'outbox_commit'):
        if x['application_id'] in offer_ids and x['occurrence_id'] in first_forward:
            offer_tails.append((first_forward[x['occurrence_id']]-x['monotonic_ns'])/1e6)
    stored=sum(x['application_id'] in offer_ids and result.get('offer_start_ns',0)<=x['utc_ns']<result.get('offer_end_ns',0) for x in events(lines(e/'server-trace.jsonl'),'influx_http_success'))
    fixed_forward=sum(start<=x['monotonic_ns']<end for x in events(gt,'uplink_result','FORWARDED_CONFIRMED'))
    resources=result.get('resources',[]); cpu={h:sum(x['cpu_s'] for x in resources if x['host']==h and x['window']=='offer') for h in ('pi','ubuntu')}
    phase={x['event']:x for x in lines(e/'phases.jsonl')}
    drain=(phase['drain_settled']['monotonic_ns']-phase['drain_start']['monotonic_ns'])/1e9 if 'drain_settled' in phase else None
    samples=lines(e/'pi-samples.jsonl')
    window_samples=[x for x in samples if start<=x['monotonic_ns']<end]
    pending_values=[x.get('experiment',{}).get('outbox',{}).get('pending') for x in window_samples]
    pending_values=[x for x in pending_values if x is not None]
    inflow=events(lines(e/'server-trace.jsonl'),'influx_http_success')
    fixed_writes=sum(result.get('offer_start_ns',0)<=x['utc_ns']<result.get('offer_end_ns',0) for x in inflow)
    return dict(drain_s=drain,offer_pending_first=pending_values[0] if pending_values else None,offer_pending_last=pending_values[-1] if pending_values else None,offer_pending_growth=(pending_values[-1]-pending_values[0]) if pending_values else None,all_window_influx_writes_per_second=fixed_writes/window,configured_cap=cap,window_seconds=window,offered=result.get('offered'),accepted=result.get('accepted'),offer_rate=result.get('offered_per_s'),forward_confirmations_per_second=fixed_forward/window,offer_cohort_influx_writes_per_second=stored/window,all_offer_persisted=result.get('influx_unique'),latency=result.get('latency'),commit_to_send_all_offer=pct(offer_tails),queue_during_forward=result.get('queue_during_forward'),queue_overlap_breakdown_ms={k:v/1e6 for k,v in overlap.items()},queue_total_ms=queue_total/1e6,worker_seconds=occupancy,worker_occupancy_fraction={k:v/window for k,v in occupancy.items()},backlogged_cycles=cycle,cpu_seconds=cpu,pi_cgroup_peak_bytes=result.get('pi_memory_peak'),pi_available_min_kib=result.get('pi_ram_min_kib'),pi_max_temp_c=result.get('pi_temp_max_c'),outbox_peak=result.get('outbox_peak'),ingress_peak_slots=result.get('ingress_peak_slots'),rejections=result.get('decisions'),resource_samples=resources)



def pacing(e):
    cfg=obj(e/'config.json',{}); gt=lines(e/'gateway-trace.jsonl')
    variant=cfg.get('experiment_variant'); starts=events(gt,'publish_start'); policy=events(gt,'pacing_policy')
    attempts=events(gt,'forward_attempt'); successes=events(gt,'uplink_result','FORWARDED_CONFIRMED')
    issues=[]
    if variant=='M2':
        starts=sorted(starts,key=lambda x:x['attempt_start_monotonic_ns'])
        gaps=[(b['attempt_start_monotonic_ns']-a['attempt_start_monotonic_ns']) for a,b in zip(starts,starts[1:]) if a['boot_id']==b['boot_id']]
        violations=[g for g in gaps if g<99_999_998] # nanosecond rounding of monotonic float
        if violations: issues.append('minimum spacing violation')
        expected=2 if cfg.get('group')=='restart' else 1
        if len(policy)!=expected or any(x['experiment_variant']!='M2' or x['max_per_second']!=10 for x in policy): issues.append('runtime policy markers')
        if {x['application_id'] for x in successes}-{x['application_id'] for x in starts}: issues.append('confirmed UUID without publish-start marker')
        if any(x['application_id'] not in {a['application_id'] for a in attempts} for x in starts): issues.append('orphan publish-start marker')
        if len(starts)>len(attempts): issues.append('extra publish starts')
        definition='actual new Paho publish API attempts, excluding retained-info waits'
    else:
        if variant!='M1' or starts or policy: issues.append('legacy policy mismatch')
        gaps=[b['monotonic_ns']-a['monotonic_ns'] for a,b in zip(attempts,attempts[1:]) if a['boot_id']==b['boot_id']]
        violations=[g for g in gaps if g<99_999_998]
        if violations: issues.append('legacy forward attempt spacing')
        definition='legacy forward_attempt trace (pre-publish proxy)'
    return dict(status='PASS' if not issues and attempts else 'FAIL',variant=variant,definition=definition,forward_attempts=len(attempts),actual_new_publish_starts=len(starts) if variant=='M2' else None,retained_info_wait_or_no_new_publish=len(attempts)-len(starts) if variant=='M2' else None,spacing_ms=pct([x/1e6 for x in gaps]),min_spacing_ms=min(gaps)/1e6 if gaps else None,pacing_violations=len(violations),policy_events=len(policy),issues=issues)


def recovery(e):
    cfg=obj(e/'config.json',{}); group=cfg.get('group')
    if group not in ('outage','restart'): return {'status':'NOT APPLICABLE'}
    before=obj(e/'before-outage-pending.json',[]); after=obj(e/'before-recovery-pending.json',[])
    gt=lines(e/'gateway-trace.jsonl'); commits={x['application_id']:x for x in events(gt,'outbox_commit')}; confirmed={x['application_id']:x for x in events(gt,'uplink_result','FORWARDED_CONFIRMED')}
    issues=[]
    if not before or not after: issues.append('missing durable pending cohort')
    for rows in (before,after):
        for device,mid,digest in rows:
            if mid not in commits or commits[mid]['uplink_digest']!=digest or mid not in confirmed: issues.append('pending UUID or digest '+mid)
    cross_pid=0
    if group=='restart':
        prior=obj(e/'before-restart-pending.json',[]); stopped=obj(e/'stopped-restart-pending.json',[])
        if not prior or prior!=stopped or stopped!=after: issues.append('restart durable rows changed')
        cross_pid=sum(mid in commits and mid in confirmed and commits[mid]['pid']!=confirmed[mid]['pid'] for _,mid,_ in after)
        if cross_pid!=len(after): issues.append('unverified cross-process delivery')
    return dict(status='PASS' if not issues else 'FAIL',pending_before_outage=len(before),pending_before_recovery=len(after),recovered_cross_pid=cross_pid,issues=issues)


def verify_run(e, save=True):
    execution=obj(e/'execution.json',{})
    checks={'reconciliation':reconcile(e),'pacing':pacing(e),'recovery':recovery(e)}
    cfg=obj(e/'config.json',{}); exp=cfg.get('experiment_variant')
    source=obj(root/'source-provenance.json',{}).get(exp,{})
    config=obj(e/'before-publish-effective-config.json',{})
    verification=obj(e/'verification.json',{})
    good=bool(source) and cfg.get('source_commit')==source.get('commit') and cfg.get('source_tree')==source.get('tree') and config.get('outbox',{}).get('attempt_start_pacing',False)==(exp=='M2') and config.get('outbox',{}).get('max_per_second')==10
    checks['provenance']=dict(status='PASS' if good else 'FAIL',source_commit=cfg.get('source_commit'),source_tree=cfg.get('source_tree'),effective_pacing=config.get('outbox',{}).get('attempt_start_pacing',False))
    checks['status']='PASS' if execution.get('result')=='COMPLETED' and verification.get('verified') and all(x['status'] in ('PASS','NOT APPLICABLE') for x in checks.values()) else 'FAIL'
    path=e/'independent-verification.json'
    if save:
        if path.exists():
            assert obj(path,{})==checks,'Previously recorded verification differs'
        else:
            path.write_text(json.dumps(checks,indent=2)+'\n')
    return checks


def fixture_rows(e):
    rows=[]
    for x in events(lines(e/'publisher.jsonl'),'source_attempt'):
        raw=json.loads(bytes.fromhex(x['raw_hex'])); raw.pop('timestamp')
        rows.append((x['phase'],x['offset_s'],x['device'],x['category'],raw))
    return rows
