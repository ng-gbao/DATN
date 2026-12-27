"""Create tables only from measured attempts in the live campaign."""
from pathlib import Path
import json, csv, statistics as stats, gzip
from collections import Counter

import os
root=Path(os.environ.get('M15_ROOT','../DATN-evidence/M15-Lite/live99')).resolve()
dest=Path.cwd()/'docs/M15'
def obj(p):
    return json.loads(p.read_text())
def records(p):
    data=p.open() if p.exists() else gzip.open(str(p)+'.gz','rt')
    with data as f:
        for row in f:
            yield json.loads(row)
def csv_file(name,rows):
    with (dest/name).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
def summarize(e):
    row=obj(e/'config.json')
    a=obj(e/'b14.json')
    data=a['measurements']
    m=a['window']
    proof=obj(e/'independent-verification.json')
    verification=obj(e/'verification.json')
    assert verification['verified'] and proof['status']=='PASS'
    duration=int(row['offer'])
    pub=next(x for x in records(e/'publisher.jsonl') if x['event']=='schedule_start')
    start=pub['scheduled_monotonic_ns']+int(row['warm'])*10**9
    end=start+duration*10**9
    c=dict(run=e.name,model=row['experiment_variant'],offered_per_s=float(row['rate'])*2,window_s=duration)
    latency=m['latency']['controlled_publish_to_influx']
    series=[]
    for d in records(e/'pi-samples.jsonl'):
        stamp=d['monotonic_ns']
        if not start<=stamp<end: continue
        sample=d.get('experiment',{}).get('outbox',{})
        if 'pending' in sample:
            series.append(((stamp-start)*1e-9,sample['pending']))
    assert len(series)>1
    t,q=zip(*series)
    r=stats.linear_regression(t,q)
    save=dict(c,offered=data['offered'],accepted=data['accepted'],influx_unique=data['influx_unique'],
              delivered_s=data['goodput_per_s'],source_to_influx_n=latency['n'],
              **{f'end_to_end_{k}_ms':latency[k] for k in ('p50','p95','p99','max')},
              queue_p95_ms=m['latency']['queue']['p95'],crosshost_bound_ms=data['crosshost_bound_ms'],
              outbox_sample_count=len(q),pending_first=q[0],pending_last=q[-1],growth=q[-1]-q[0],
              slope_messages_s=r.slope,outbox_peak=data['outbox_peak'],outbox_final=data['outbox_final'],
              ingress_peak=data['ingress_peak_slots'],inbox_peak=data['inbox_pending_peak'],drain_s=m['drain_s'],
              ipv4_offer_bytes=data['ip_offer_bytes'],ipv4_total_bytes=data['ip_all_bytes'],
              cpu_pi_s=m['cpu_seconds']['pi'],cpu_vm_s=m['cpu_seconds']['ubuntu'],pi_cgroup_max_bytes=data['pi_memory_peak'],
              pi_temp_max_c=data['pi_temp_max_c'],pi_available_min_kib=data['pi_ram_min_kib'],
              warnings=sum(x['event']=='icmp_warning' for x in records(e/'phases.jsonl')))
    live=set()
    completed=[]
    cleanup=[]
    boundary=start
    points=[]
    for event in records(e/'gateway-trace.jsonl'):
        ns=event['monotonic_ns']
        while boundary<=end and boundary<=ns:
            points.append(len(live))
            boundary+=15*10**9
        if event['event']=='outbox_commit':
            mid=event['application_id']
            assert mid not in live
            live.add(mid)
        if event['event']=='forward_cleanup_commit':
            live.remove(event['application_id'])
            cleanup.append(ns)
    while boundary<=end:
        points.append(len(live))
        boundary+=15*10**9
    assert not live and len(points)==duration//15+1
    save.update(logical_start=points[0],logical_end=points[-1],logical_growth=points[-1]-points[0],
                last_cleanup_after_offer_s=(max(cleanup)-end)/1e9,network_capture_drops=data['capture_drops'],
                confirmed_rate=m['forward_confirmations_per_second'],in_window_cohort_writes_s=m['offer_cohort_influx_writes_per_second'],
                rejection_counts=json.dumps(data['decisions'],sort_keys=True),outbox_peak_bytes=data['outbox_peak_bytes'],
                ingress_peak_bytes=data['ingress_peak_bytes'],inbox_peak_bytes=data['inbox_pending_bytes_peak'],
                tcp_offer_payload_bytes=sum(x['tcp_payload_bytes'] for x in data['traffic'] if x['phase']=='offer'),
                ip_bytes_per_offered=data['ip_per_offered'],ip_bytes_per_stored=data['ip_per_unique'])
    return save, [dict(run=e.name,second=15*i,logical_pending=n) for i,n in enumerate(points)]
def main():
    values=[]
    timeline=[]
    stages=[]
    traffic=[]
    usage=[]
    for e in sorted((root/'evidence').glob('[01][0-9]-*')):
        if not (e/'b14.json').exists():continue
        row,samples=summarize(e)
        timeline.extend(samples)
        key=dict(run=e.name)
        a=obj(e/'b14.json')
        values.append(row)
        for label,dist in a['window']['latency'].items():
            stages.append(dict(key,stage_ms=label,**dist))
        usage.extend(dict(key,**r) for r in a['measurements']['resources'])
        traffic.extend(dict(key,**r) for r in a['measurements']['traffic'])
        print(e.name, row['offered'],row['influx_unique'],round(row['end_to_end_p95_ms']/1000,3),row['growth'],row['warnings'])
    for name,rows in [('live_runs',values),('queues',timeline),('latency',stages),('network',traffic),('resources',usage)]:
        csv_file('m15_'+name+'.csv',rows)
if __name__=='__main__':
    main()
