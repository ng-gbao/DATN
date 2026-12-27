"""Run from repository root. Inputs are aggregate CSVs, with optional private checks."""
import csv
import os
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
M15 = HERE.parent / 'M15'
LIVE = Path('../DATN-evidence/M15-Lite/live99')
TAG = 'ca13aa4c5d845de1ce73e26046217b27594d9c73'


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def load(private=False):
    subprocess.run(['sha256sum', '--quiet', '-c', 'M15_LIVE.sha256'], cwd=M15, check=True)
    subprocess.run(['sha256sum', '--quiet', '-c', 'SHA256SUMS'], cwd='results', check=True)
    subprocess.run(['git','diff','--exit-code',TAG,'--','results'], check=True)
    runs = read(M15/'m15_live_runs.csv')
    ids = read(M15/'m15_evidence_index.csv')
    configs = read(HERE/'workload.csv')
    assert len(configs)==13 and configs.pop()['id'].startswith('13-')
    if sys.flags.optimize:
        raise RuntimeError('Verification requires assertions')
    assert len(runs)==len(ids)==len(configs)==12
    assert len({v['attempt'] for v in ids})==12
    clocks = read(M15/'m15_latency.csv')
    net = read(M15/'m15_network.csv')
    resources = read(M15/'m15_resources.csv')
    queues = read(M15/'m15_queues.csv')
    if private:
        subprocess.run(['sha256sum','--quiet','-c','LIVE.sha256'],cwd=LIVE,check=True)
    for i,(r,v,c) in enumerate(zip(runs,ids,configs)):
        name=r['run']
        r['all_including_warm']=v['all_including_warm']
        assert int(v['all_including_warm'])==int(r['offered'])+2*round(float(c['rate'])*15)
        assert name==v['label']==c['id'] and v['attempt']==c['run']
        assert v['verification']=='PASS' and v['model']==r['model']==c['experiment_variant']
        assert v['pair_sha256']==ids[i^1]['pair_sha256']
        rate=int(float(r['offered_per_s']))
        assert rate==float(c['rate'])*int(c['devices'])
        assert int(c['offer'])==int(r['window_s'])==(60 if i<6 else 900)
        assert int(c['warm'])==15 and c['valid']=='1'
        assert int(r['source_to_influx_n'])==int(r['offered'])
        assert int(r['offered'])==rate*int(c['offer'])==int(r['accepted'])==int(r['influx_unique'])
        assert int(r['network_capture_drops'])==int(r['outbox_final'])==0
        clock,=[x for x in clocks if x['run']==name and x['stage_ms']=='controlled_publish_to_influx']
        assert float(clock['p95'])==float(r['end_to_end_p95_ms']) and clock['n']==r['offered']
        assert 0<float(r['crosshost_bound_ms'])<125
        traffic=[x for x in net if x['run']==name and x['phase']=='offer']
        assert sorted(x['direction'] for x in traffic)==['down','up']
        assert sum(int(x['ip_bytes']) for x in traffic)==int(r['ipv4_offer_bytes'])
        curve=[x for x in queues if x['run']==name]
        assert [int(x['second']) for x in curve]==list(range(0,int(c['offer'])+1,15))
        assert int(curve[-1]['logical_pending'])-int(curve[0]['logical_pending'])==int(r['logical_growth'])
        cpu,=[x for x in resources if x['run']==name and x['host']=='pi' and x['role']=='python' and x['window']=='offer']
        assert abs(float(cpu['percent_one_core'])-100*float(cpu['cpu_s'])/float(cpu['seconds']))<1e-6
        assert int(cpu['rss_peak_kib'])>0 and int(cpu['cgroup_peak_bytes'])>0
        if private:
            e=LIVE/'evidence'/name
            obj=lambda path:json.loads(path.read_text())
            assert obj(e/'independent-verification.json')['status']=='PASS'
            assert obj(e/'verification.json')['verified']
            assert obj(e/'config.json')['run']==v['attempt']
            assert all((e/f'clock-{host}-{phase}.txt').stat().st_size for host in ['ubuntu','pi'] for phase in ['before','during','after'])
            for side in ['gateway','server']:
                t=obj(e/f'{side}-trace.status.json')
                assert t['dropped']==t['errors']==0
    assert sum(int(r['offered']) for r in runs[6:])==48600
    assert len({(r['model'],r['offered_per_s']) for r in runs[6:]})==6
    old=read(HERE.parent/'M14/m14_pairs.csv')
    pairs=[]
    for i in (-2,-1):
        q=old[i]
        assert q['n']=='600' and q['only_a']==q['only_b']=='0'
        assert q['comparable']=='True'
        m1,m2=('a','b') if q['a'].startswith('03-m1') else ('b','a')
        pairs.append((json.loads(q[m1+'_ms'])[1], json.loads(q[m2+'_ms'])[1]))
    for i,p in enumerate(read(M15/'m15_live_pairs.csv')):
        pair=sorted(runs[i*2:i*2+2],key=lambda x:x['model'])
        values=tuple(float(x['end_to_end_p95_ms']) for x in pair)
        assert values==(float(p['p95_m1_ms']),float(p['p95_m2_ms']))
        if i<3: pairs.append(values)
    assert len(pairs)==5
    assert len(read(HERE.parent/'M14/m14_runs.csv'))==39 and len(old)==20
    for pos,x in enumerate(read(M15/'m15_live_pairs.csv')):
        assert x['runs'].split(' / ')==[r['run'] for r in runs[2*pos:2*pos+2]]
    for r in runs:
        name=r['run']
        assert sum(int(x['ip_bytes']) for x in net if x['run']==name and x['phase']=='all')==int(r['ipv4_total_bytes'])
        assert int(r['influx_unique'])==int(r['offered'])
        series=[int(q['logical_pending']) for q in queues if q['run']==name]
        assert int(r['logical_start'])==series[0] and int(r['logical_end'])==series[-1]
        assert abs(float(r['delivered_s'])*int(r['window_s'])-round(float(r['delivered_s'])*int(r['window_s'])))<1e-6
    assert Counter({x['disposition']:int(x['count']) for x in read(HERE/'history_counts.csv')})==Counter(stored=1948,manual_restore=72,unknown_original=102,RATE_LIMIT_EXCEEDED=31)
    assert sum(x['result']=='ABORTED' for x in read(HERE.parent/'M14/m14_attempts.csv'))==11
    assert len(queues)==396 and len(resources)==144
    assert sum(int(x['messages']) for x in read(HERE/'node.csv'))==321
    assert list(read(HERE/'broker.csv')[0].values())==list('10011111')
    assert [x['logical_growth'] for x in runs[-2:]]==['317','933']
    if private:
        import tempfile
        private_dir=LIVE.parent/'m16-private'
        for entry in (private_dir/'M15_LIVE.sha256').read_text().splitlines():
            digest,name=entry.split()
            original=private_dir/name
            target=original if original.exists() else M15/name
            assert __import__('hashlib').sha256(target.read_bytes()).hexdigest()==digest,name
        os.environ["M15_ROOT"]=str(LIVE.resolve())
        with tempfile.TemporaryDirectory(dir=LIVE.parent) as tmp:
            scratch=Path(tmp)/'docs/M15'
            scratch.mkdir(parents=True)
            for script in (HERE/'handover.py',LIVE/'tools/finalize.py'):
                subprocess.run([sys.executable,'-B',script.resolve()],cwd=tmp,check=True)
            for f in scratch.glob('*.csv'):
                ref=M15/f.name if f.name not in ['m15_node_intervals.csv','m15_broker.csv'] else LIVE.parent/'m16-private'/f.name
                assert f.read_bytes()==ref.read_bytes(), f.name
        subprocess.run(['sha256sum','--quiet','-c','M15_LIVE.sha256'],cwd=M15,check=True)
    return runs,pairs,queues,resources


if __name__=='__main__':
    print('PASS',list(map(len,load('--private' in sys.argv))))
