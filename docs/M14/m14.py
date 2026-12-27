"""Run from repository root. Export aggregates and private line references only."""
import csv
import json
import re
import statistics
from pathlib import Path
from collections import Counter

root = Path('../DATN-evidence/Gateway/.local/reports')
old = root/'m11-finalization-20261217T180004Z'
new = root/'m12-resume-20261221/evidence'

def rows(path):
    with open(path) as f:
        yield from csv.DictReader(f)

def events(path, name):
    with open(path/(name+'.jsonl')) as f:
        yield from map(json.loads, f)

def save(name, data):
    with open('docs/M14/m14_'+name+'.csv','w') as f:
        w = csv.DictWriter(f, list(data[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(data)

def pct(values):
    if not values:
        return ['MISSING']*2
    return [round(statistics.median(values),5),round(statistics.quantiles(values,n=100,method='inclusive')[94],5)] if len(values)>1 else values*2

def stored(path, filename='influx.csv'):
    with open(path/filename) as f:
        return {r[-1] for r in csv.reader(f) if r and len(r[-1])==36}

def table(name):
    return list(rows('results/m11/'+name+'-results.csv'))

traffic = table('traffic')

pairs = {}
runs = []
for t in table('throughput'):
    if t['group'] in ('composition','sweep') and t['verified']=='True':
        pairs.setdefault(t['scenario']+'-'+t['rep'],[]).append((t['id'],old/t['evidence_path'],t))
for p in sorted(new.glob('0[1-6]-*')):
    pairs.setdefault(p.name[6:],[]).append((p.name,p,None))
pairs['target-a'].append(('01-m0-target',root/'m13-finalization-20261221/evidence/01-m0-target',None))
comparisons = []
for key, group in pairs.items():
    models = {}
    for name,p,t in sorted(group):
        pub = list(events(p,'publisher'))
        offer = [x for x in pub if x['event']=='source_attempt' and x['phase']=='offer']
        start = pub[0]['scheduled_monotonic_ns'] + pub[0]['warm_s']*10**9
        end = start + pub[0]['offer_s']*10**9
        gw = list(events(p,'gateway-trace'))
        db = stored(p)
        ids = {x['application_id'] for x in offer} & db
        done = {}
        server = list(events(p,'server-trace'))
        for x in server:
            if x['event']=='influx_http_success':
                done.setdefault(x['application_id'],x['utc_ns'])
        counts = Counter(x['application_id'] for x in offer)
        lat = {x['application_id']:(done[x['application_id']]-x['utc_ns'])/1e6 for x in offer
               if x['application_id'] in ids & done.keys() and counts[x['application_id']]==1}
        models[name] = ids,lat
        warm_ids = {x['application_id'] for x in pub if x['event']=='source_attempt' and x['phase']=='warm'}
        assert db == ids | (warm_ids & db)
        assert not ids & warm_ids
        m2 = 'm2' in name
        attempts = [x for x in gw if x['event']=='forward_attempt']
        starts = [x.get('attempt_start_monotonic_ns',x['monotonic_ns']) for x in gw
                  if x['event']==('publish_start' if m2 else 'forward_attempt')]
        times = [s for s in starts if start<=s<end]
        gaps = [(b-a)/1e6 for a,b in zip(times,times[1:])]
        results = [x for x in gw if x['event']=='uplink_result']
        durations = [(r['monotonic_ns']-a['monotonic_ns'])/1e6 for a,r in zip(attempts,results)
                     if r['reason']=='FORWARDED_CONFIRMED' and start<=a['monotonic_ns']<end]
        assert len(results)==len(attempts)
        assert all(a['occurrence_id']==r['occurrence_id'] for a,r in zip(attempts,results))
        ip = [x for x in traffic if x['id']==name]
        def total(phase):
            return sum(int(x['ip_bytes']) for x in ip if x['phase']==phase)
        monitor = 'pi-samples' if (p/'pi-samples.jsonl').exists() else 'pi-monitor'
        samples = list(events(p,monitor))
        proc = [(x,y) for x in samples for y in x.get('processes',[]) if str(y['pid'])==str(gw[0]['pid']) and 'user_ticks' in y]
        first,last = proc[0],proc[-1]
        sec = (last[0]['monotonic_ns']-first[0]['monotonic_ns'])/1e9
        cpu = sum(last[1][k]-first[1][k] for k in ('user_ticks','system_ticks'))/first[0]['ticks_hz']
        digest = {x['raw_digest'] for x in offer}
        received = {x['occurrence_id']:x['bytes'] for x in gw if x['event']=='gateway_receive' and x['raw_digest'] in digest}
        sent = [x for x in attempts if x['occurrence_id'] in received]
        quality = next((x for x in table('data-quality') if x['id']==name),{})
        bound = next((x['crosshost_bound_ms'] for x in table('latency') if x['id']==name and x['crosshost_bound_ms']),None)
        if not t:
            v = json.loads((p/'verification.json').read_text())
            bound = v['clock_bound_ms']
            assert len(ids)==v['unique_influx']
        else:
            assert len(ids)==int(t['influx_unique'])
        decisions = Counter(x['reason'] for x in gw+server if x['event'] in ('application_decision','server_decision') and x.get('occurrence_id') in received)
        if t:
            assert int(quality['influx_unique'])==len(ids)
            assert int(t['accepted'])==len(ids)
        if not t:
            assert decisions['ACCEPTED']==len(ids)
        phases = {}
        bounds = Counter()
        for f in sorted(p.glob('clock-*-*.txt')):
            _,host,phase = f.stem.split('-')
            def value(field):
                return abs(float(re.search('^'+field+r' +: +([-+.0-9]+)',f.read_text(),re.M)[1]))
            assert re.search('Leap status +: +Normal',f.read_text())
            phases[host+'_'+phase] = value('System time')*1000
            bounds[phase]+=1000*(value('System time')+value('Root dispersion')+value('Root delay')/2)
        assert abs(max(bounds.values())-float(bound))<0.001
        assert len(phases)==6 and bound
        assert len(db)==len({x['application_id'] for x in gw if x['event']=='outbox_commit'}) or 'm0' in name
        if (p/'ip-headers.csv').exists():
            packets = list(rows(p/'ip-headers.csv'))
            fixed = pub[0]['utc_ns']+start-pub[0]['monotonic_ns']
            assert sum(int(x['ip_bytes']) for x in packets if fixed<=int(x['epoch_ns'])<fixed+end-start)==(total('offer') if t else v['offer_ip_bytes'])
        if key.startswith(('clean','mixed','noisy')):
            assert len(received)==len(offer)
            assert len(db)==len(ids)+120
        if t:
            assert abs(next(float(x['p95']) for x in table('latency') if x['id']==name and x['stage']=='controlled_publish_to_influx')-pct(list(lat.values()))[1])<0.001
        else:
            assert abs(v['cross_p95_ms']-pct(list(lat.values()))[1])<0.001
        assert all(x.get('status')==204 for x in server if x['event']=='influx_http_success')
        assert db <= done.keys()
        covered = first[0]['utc_ns']<=pub[1]['utc_ns'] and last[0]['utc_ns']>=max(done.values())
        runs.append(dict(id=name,run=gw[0]['run_id'],path=str(p.relative_to(root)),offer=len(offer),
            offer_bytes=sum(x['bytes'] for x in offer),accepted=t['accepted'] if t else len(ids),
            decisions=t['decisions'] if t else str(dict(decisions)),stored=len(ids),lat_n=len(lat),
            p50_ms=pct(list(lat.values()))[0],p95_ms=pct(list(lat.values()))[1],bound_ms=bound,
            offer_ip=total('offer')+total('outage') if t else v['offer_ip_bytes'],
            capture_ip=total('all') if t else sum(int(x['ip_bytes']) for x in rows(p/'ip-headers.csv')),
            capture_unique=len(db),all_attempts=len(attempts),all_attempt_bytes=sum(x['bytes'] for x in attempts),
            confirmed=sum(x.get('reason')=='FORWARDED_CONFIRMED' for x in gw),
            offer_starts=len(times),gap_n=len(gaps),gap50_ms=pct(gaps)[0],gap95_ms=pct(gaps)[1],
            starts_s=len(times)/pub[0]['offer_s'],pi_python_full_s=round(cpu,5),
            pid_window_s=sec,cpu_pct_core=100*cpu/sec,cpu_per_capture_unique=cpu/len(db) if covered else None,coverage=covered,
            rss_max_kib=max(y['rss_kib'] for x,y in proc),cg_max_B=max(x['cgroup_memory'] for x in samples if x.get('cgroup_memory')),
            valid=quality.get('valid_offered',len(ids)),forward_offer_n=len(sent),
            forward_offer_B=sum(x['bytes'] for x in sent),overhead_vs_raw_B=sum(x['bytes']-received[x['occurrence_id']] for x in sent),
            pub_bytes=sum(x['bytes'] for x in pub if x['event']=='source_attempt'),
            cleanup=sum(x['event']=='forward_cleanup_commit' for x in gw),
            offset_abs_ms=str(phases),sync_files=len(phases),
            attempt_confirm_n=len(durations),attempt_confirm_ms=pct(durations),gap_min_ms=min(gaps),
            server_ack=sum(x['event']=='server_subscriber_ack' for x in events(p,'server-trace'))))
    for a,b in zip(models,list(models)[1:]):
        left,right=models[a][0],models[b][0]
        common=left & right
        sample=common & models[a][1].keys() & models[b][1].keys()
        comparisons.append(dict(a=a,b=b,only_a=len(left-right),only_b=len(right-left),common=len(common),n=len(sample),
            a_ms=pct([models[a][1][i] for i in sample]),b_ms=pct([models[b][1][i] for i in sample]),
            comparable=key!='noisy-3'))
save('runs',runs)
save('pairs',comparisons)


# Keep run-scoped UUIDs in memory only. Source line numbers index private files.
history = []
for p in [old/'evidence/attempts/sweep-two-1-m1/attempt-01',new/'historical-aborted/05-m2-target-b']:
    trace = list(events(p,'gateway-trace'))
    accepted = {x['application_id'] for x in trace if x['event']=='outbox_commit'}
    delivered = stored(p)
    pending = accepted-delivered
    if p.name=='attempt-01':
        replay = root/'g10-replay-20261220T161506Z'
        assert pending=={x['application_id'] for x in events(replay,'replay-source')}
        assert (len(accepted),len(delivered),len(pending))==(1492,1390,102)
        state='unknown_original'
    else:
        recovery = new/'pending-recovery'
        assert pending=={x['application_id'] for x in events(recovery,'gateway-trace') if x['event']=='forward_attempt'}
        assert (len(accepted),len(delivered),len(pending))==(630,558,72)
        state='manual_restore'
    assert delivered <= accepted
    recovered = stored(replay/'evidence/replay-attempt-01') if state=='unknown_original' else stored(recovery,'original-timestamp-influx.csv')
    assert pending == recovered
    pubacks = {x['source_id'] for x in events(p,'publisher') if x['event']=='source_puback'}
    assert len(accepted)==sum(x['event']=='outbox_commit' for x in trace)
    by_occ = {x['occurrence_id']:x['reason'] for x in trace if x['event']=='application_decision'}
    reasons = {x['raw_digest']:by_occ[x['occurrence_id']] for x in trace if x['event']=='gateway_receive' and x['occurrence_id'] in by_occ}
    for line,x in enumerate(events(p,'publisher'),1):
        if x['event']=='source_attempt':
            assert x['source_id'] in pubacks
            uid=x['application_id']
            history.append(dict(run=trace[0]['run_id'],publisher_line=line,category=x['category'],
                disposition=state if uid in pending else 'stored' if uid in delivered else reasons[x['raw_digest']]))
save('history',history)


# Retain all dispositions, including interrupted work and independent re-verification.
ledger = []
for item in rows('results/m11/run-attempt-ledger.csv'):
    if item['result']=='COMPLETED' and item['selected']=='True':
        continue
    p = old/item['path']
    def count_events(stream, event):
        if not (p/(stream+'.jsonl')).exists():
            return 'MISSING'
        return sum(x['event']==event for x in events(p,stream))
    ledger.append(dict(run=item['execution_id'],result=item['result'],selected=item['selected'],
        verified=item['verified'],path=item['path'],emitted=count_events('publisher','source_attempt'),
        puback=count_events('publisher','source_puback'),received=count_events('gateway-trace','gateway_receive'),
        committed=count_events('gateway-trace','outbox_commit' if item['planned_id'].endswith('m1') else 'raw_spool_commit'),
        stored_snapshot=len(stored(p)) if (p/'influx.csv').exists() else 'MISSING'))
save('attempts',ledger)
