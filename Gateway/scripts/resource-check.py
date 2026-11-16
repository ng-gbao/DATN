"""Bounded VM measurements; never an ARM/SD-card capacity certification.
Run under scripts/resource-check.sh. Evidence is append-only per timestamped run.
"""
import argparse
import csv
import json
import os
import random
import sqlite3
import statistics
import subprocess
import threading
import time
from pathlib import Path
from gateway.mqtt import Connection
from scripts.node import payload

ROOT=Path.cwd()

def systemctl(*args):
    return subprocess.check_output(['systemctl','--user',*args],text=True).strip()

def usage(pid):
    fields=Path(f'/proc/{pid}/stat').read_text().split()
    status=dict(line.split(':',1) for line in Path(f'/proc/{pid}/status').read_text().splitlines() if ':' in line)
    io=dict(line.split(':',1) for line in Path(f'/proc/{pid}/io').read_text().splitlines())
    return dict(cpu_s=(int(fields[13])+int(fields[14]))/os.sysconf('SC_CLK_TCK'),
                rss_kib=int(status['VmRSS'].split()[0]),hwm_kib=int(status['VmHWM'].split()[0]),
                write_bytes=int(io['write_bytes']),wchar=int(io['wchar']))

def sizes(folder):
    return {p.name:p.stat().st_size for p in folder.iterdir() if p.is_file() and (p.name.startswith('gateway') or p.name.startswith('replay'))}

def await_condition(predicate,timeout=15):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        if predicate():return
        time.sleep(.05)
    assert predicate(),'Timed out waiting for observable condition'

def read_summary(folder):
    try:return json.loads((folder/'gateway.summary.json').read_text())
    except FileNotFoundError:return {}

def run_case(parent,label,source,rate,duration,rotation=False):
    folder=parent/label;folder.mkdir(mode=0o700)
    config=folder/'run.toml'
    config.write_text('[replay]\nsqlite_path='+json.dumps(str(folder/'replay.sqlite3'))+'\n[logging]\nlog_path='+json.dumps(str(folder/'gateway.jsonl'))+'\n'+('max_bytes=65536\nbackup_count=7\n' if rotation else ''))
    unit='simugw-audit-'+str(os.getpid())+'-'+label
    log=folder/'process.log'
    command=['systemd-run','--user','--quiet','--unit='+unit,
        '-p','WorkingDirectory='+str(ROOT),'-p','EnvironmentFile='+str(ROOT/'.local/runtime/gateway.env'),
        '-p','Environment=PYTHONPATH='+str(source),'-p','Environment=PYTHONPYCACHEPREFIX='+str(ROOT/'.local/cache/python'),
        '-p','MemoryHigh=96M','-p','MemoryMax=128M','-p','MemorySwapMax=0',
        '-p','StandardOutput=append:'+str(log),'-p','StandardError=append:'+str(log),
        str(ROOT/'.venv/bin/python'),'-m','gateway','--config',str(config)]
    credentials=json.loads((ROOT/'.local/runtime/credentials.json').read_text())
    received=[];clients=[];sent=[];errors=[]
    receiver=Connection('127.0.0.1',8883,'receiver',credentials['receiver'],str(ROOT/'.local/runtime/mock-ca.crt'),
        lambda msg:received.append(json.loads(msg.payload)),'gateway/forward')
    assert receiver.start();clients.append(receiver)
    started=False
    try:
        subprocess.run(command,check=True);started=True
        await_condition(lambda:log.exists() and '"outcome": "started"' in log.read_text())
        pid=int(systemctl('show',unit,'-p','MainPID','--value'))
        local_pid=int(systemctl('show','simugw-local','-p','MainPID','--value'))
        server_pid=int(systemctl('show','simugw-server','-p','MainPID','--value'))
        cg=Path('/sys/fs/cgroup'+systemctl('show',unit,'-p','ControlGroup','--value'))
        for device in ['node_01','node_02']:
            c=Connection('127.0.0.1',1883,device,credentials[device]);assert c.start();clients.append(c)
        n=round(rate*duration)
        def publish(index):
            try:
                rng=random.Random(4100+index)
                device=f'node_0{index+1}'
                deadline=time.monotonic()
                for _ in range(n):
                    raw=payload(device,rng)
                    assert clients[index+1].publish(f'node/{device}/data',raw)=='FORWARDED_CONFIRMED'
                    sent.append(json.loads(raw)['message_id'])
                    deadline+=1/rate
                    time.sleep(max(0,deadline-time.monotonic()))
            except BaseException as error:errors.append(repr(error))
        before=usage(pid);start=time.monotonic();samples=[]
        threads=[threading.Thread(target=publish,args=(i,)) for i in range(2)]
        for thread in threads:thread.start()
        with (folder/'samples.jsonl').open('w') as evidence:
            while any(t.is_alive() for t in threads):
                sample=dict(elapsed_s=time.monotonic()-start,gateway=usage(pid),local=usage(local_pid),server=usage(server_pid),files=sizes(folder))
                sample['cgroup_current_bytes']=int((cg/'memory.current').read_text())
                samples.append(sample);evidence.write(json.dumps(sample)+'\n');evidence.flush()
                time.sleep(.1)
        for thread in threads:thread.join()
        assert not errors,errors
        await_condition(lambda:read_summary(folder).get('received')==2*n)
        summary=read_summary(folder)
        await_condition(lambda:len(received)==summary['forwarded_confirmed'])
        busy_end=time.monotonic();busy_usage=usage(pid)
        # A bounded quiet period tests queue drain and post-load retention.
        time.sleep(10)
        after=usage(pid)
        active_files=sizes(folder)
        cgroup={name:(cg/name).read_text().strip() for name in ['memory.max','memory.high','memory.swap.max','memory.current','memory.peak','memory.events']}
        events=[json.loads(line) for p in folder.glob('gateway.jsonl*') for line in p.read_text().splitlines()]
        lat=[r['latency_ms'] for r in events if r['reason_code']!='ACCEPTED']
        rejected=sum(summary['rejected_by_reason'].values())
        assert summary['received']==summary['accepted']+rejected==2*n
        assert summary['accepted']==summary['forwarded_confirmed'] and summary['forward_failed']==0
        assert len({r['message_id'] for r in received})==len(received)
        assert {r['message_id'] for r in received}<=set(sent)
        assert rejected==0 if rate<=5 else summary['rejected_by_reason'].get('RATE_LIMIT_EXCEEDED',0)>0
        assert max(s['gateway']['rss_kib'] for s in samples)<128*1024
        assert sum(active_files.values())<256*1024*1024
        assert sum(v for k,v in active_files.items() if k.startswith('gateway.jsonl'))<=32*1024*1024
        record=dict(label=label,source=str(source),per_device_rate=rate,requested_duration_s=duration,observed_duration_s=busy_end-start,
            sent=len(sent),summary=summary,receiver_count=len(received),initial=before,busy_end=busy_usage,after_idle=after,
            peak_gateway_rss_kib=max(s['gateway']['rss_kib'] for s in samples),peak_local_rss_kib=max(s['local']['rss_kib'] for s in samples),
            peak_server_rss_kib=max(s['server']['rss_kib'] for s in samples),
            peak_combined_gateway_local_rss_kib=max(s['gateway']['rss_kib']+s['local']['rss_kib'] for s in samples),
            cpu_percent_one_core=100*(busy_usage['cpu_s']-before['cpu_s'])/(busy_end-start),
            latency_mean_ms=statistics.mean(lat),latency_p95_ms=sorted(lat)[int(.95*(len(lat)-1))],latency_max_ms=max(lat),
            latency_population='retained JSONL final outcomes; excludes socket/ingress wait',cgroup=cgroup,active_files=active_files,
            peak_files_bytes=max(sum(s['files'].values()) for s in samples),
            temp_files=[p.name for p in folder.glob('*.tmp')],result='PASS')
        (folder/'receiver.json').write_text(json.dumps(received))
        (folder/'sent-ids.json').write_text(json.dumps(sent))
        (folder/'result.json').write_text(json.dumps(record,indent=2))
        print(json.dumps(dict(label=label,sent=len(sent),accepted=summary['accepted'],rejected=rejected,
                             rss_kib=record['peak_gateway_rss_kib'],result='PASS')),flush=True)
        return record
    finally:
        for c in clients:c.close()
        if started:subprocess.run(['systemctl','--user','stop',unit],check=True)
        if (folder/'replay.sqlite3').exists():
            with sqlite3.connect('file:'+str(folder/'replay.sqlite3')+'?mode=ro',uri=True) as db:
                (folder/'sqlite-final.json').write_text(json.dumps(dict(rows=db.execute('SELECT COUNT(*) FROM replay').fetchone()[0],pages=db.execute('PRAGMA page_count').fetchone()[0],page_size=db.execute('PRAGMA page_size').fetchone()[0])))

def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline-source',type=Path,required=True);p.add_argument('--soak-seconds',type=int,default=660)
    a=p.parse_args()
    assert 1<=a.soak_seconds<=900
    folder=ROOT/'.local/reports/audit-fix'/('resources-'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime()))
    folder.mkdir(mode=0o700)
    results=[]
    for prefix,source in [('before',a.baseline_source),('after',ROOT/'src')]:
        for rate in (2,5,30):results.append(run_case(folder,f'{prefix}-{rate}',source,rate,15))
    results.append(run_case(folder,'sustained-2',ROOT/'src',2,a.soak_seconds,rotation=True))
    (folder/'results.json').write_text(json.dumps(results,indent=2))
    print('Evidence: '+str(folder),flush=True)

if __name__=='__main__':main()
