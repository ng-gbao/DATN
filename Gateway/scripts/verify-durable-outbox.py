"""Bounded real DATN-Server verification; no Server/broker/volume reconfiguration.

Temporarily stops the installed processing service and uses a controlled child
with isolated state. A private TCP relay isolates only that child's TLS stream.
All children, relay sockets and the original processing service are restored in
finally. Actual Influx rows and Grafana API responses are retained as evidence.
"""
import base64
import csv
import io
import json
import os
import random
import sqlite3
import subprocess
import sys
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, ProxyHandler, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gateway.mqtt import Connection
from scripts.node import payload
from scripts.outbox_test_support import Relay

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT.parent / 'Server'


def command(args, cwd=ROOT):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=45)
    if result.returncode:
        raise RuntimeError('Command failed: ' + ' '.join(args[:4]))
    return result.stdout


def compose(*args):
    return command(['docker', 'compose', *args], SERVER)


def wait(predicate, seconds=30):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(.1)
    raise AssertionError('Observable condition timed out')


def rows():
    flux = 'from(bucket: "telemetry") |> range(start: 0) |> filter(fn: (r) => r._measurement == "telemetry")'
    raw = compose('exec', '-T', 'influxdb', 'sh', '-c',
                  'exec influx query --raw --org "$DOCKER_INFLUXDB_INIT_ORG" --token "$(cat /run/secrets/influx_token)" "$1"', 'sh', flux)
    result, header = [], None
    for row in csv.reader(io.StringIO(raw)):
        if not row or row[0].startswith('#'): continue
        if '_field' in row: header = row
        elif header: result.append(dict(zip(header, row)))
    return result


def canonical(row):
    return tuple(row[k] for k in ('_time','_field','_value','device_id','gateway_id','message_id'))


def grafana(path, data=None):
    password = (SERVER/'secrets/grafana_password').read_text().strip()
    auth = base64.b64encode(('admin:'+password).encode()).decode()
    req = Request('http://127.0.0.1:3000'+path, data=None if data is None else json.dumps(data).encode(),
                  headers={'Authorization':'Basic '+auth,'Content-Type':'application/json'})
    with build_opener(ProxyHandler({})).open(req,timeout=30) as response: return json.load(response)


class Run:
    def __init__(self):
        os.umask(0o077)
        self.run = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        self.out = ROOT/'.local/reports'/('milestone03-'+self.run);self.out.mkdir(parents=True,mode=0o700)
        self.tests=[];self.sources={};self.clients=[];self.proc=None;self.handle=None
        self.relay=Relay()
        self.db=self.out/'replay.sqlite3';self.log=self.out/'gateway.jsonl';self.cfg=self.out/'profile.toml'
        self.creds=json.loads((ROOT/'.local/runtime/credentials.json').read_text())
        self.env=dict(os.environ,PYTHONPATH=str(ROOT/'src'),PYTHONPYCACHEPREFIX=str(ROOT/'.local/cache/python'),
            GW_LOCAL_MQTT_USERNAME='gateway_local',GW_LOCAL_MQTT_PASSWORD=self.creds['gateway_local'],
            DATN_MQTT_USERNAME='gateway',DATN_MQTT_PASSWORD=(SERVER/'secrets/gateway_password').read_text().strip())
        self.configure(32)
        self.capture=[]
        self.observer=Connection('127.0.0.1',8884,'consumer',(SERVER/'secrets/consumer_password').read_text().strip(),
            str(SERVER/'secrets/ca.crt'),lambda m:self.capture.append(dict(raw=m.payload.decode(),qos=m.qos,retain=m.retain)), 'gateway/forward')
        self.clients.append(self.observer);assert self.observer.start()
        self.nodes={}
        for device in ['node_01','node_02']:
            c=Connection('127.0.0.1',1883,device,self.creds[device]);assert c.start();self.nodes[device]=c;self.clients.append(c)
        self.result={'run':self.run,'outcome':'RUNNING','tests':self.tests}

    def configure(self,capacity):
        # Loader merges common defaults. Explicitly preserve real CA verification.
        text=(ROOT/'config/datn-server.toml').read_text()
        text=text.replace('port = 8884',f'port = {self.relay.port}').replace('log_path = ".local/logs/integration-gateway.jsonl"','log_path = '+json.dumps(str(self.log)))
        # Separate table overrides must occur in the original table.
        text=text.replace('[server_mqtt]','[server_mqtt]\nconnect_timeout_seconds=0.3\npublish_ack_timeout_seconds=0.7')
        text+='\n[replay]\nsqlite_path='+json.dumps(str(self.db))+'\n[outbox]\nmax_pending_messages='+str(capacity)+'\n'
        self.cfg.write_text(text)

    def save(self,name,value): (self.out/name).write_text(json.dumps(value,indent=2)+'\n')

    def check(self,name,evidence):
        self.tests.append(dict(name=name,status='PASS',evidence=evidence));self.save('result.json',self.result)
        print(json.dumps(self.tests[-1]),flush=True)

    def summary(self):
        try:
            value=json.loads(self.log.with_suffix('.summary.json').read_text())
            return value if self.proc and value.get('process_id')==self.proc.pid else {}
        except (FileNotFoundError,json.JSONDecodeError):return {}

    def start(self,ready=True):
        self.handle=(self.out/'process.log').open('a')
        self.proc=subprocess.Popen([str(ROOT/'.venv/bin/python'),'-m','gateway','--config',str(self.cfg)],
            cwd=ROOT,env=self.env,stdout=self.handle,stderr=subprocess.STDOUT)
        wait(lambda:self.summary().get('health',{}).get('status')==('ready' if ready else 'degraded'))
        assert self.proc.poll() is None

    def stop(self,abrupt=False):
        if self.proc and self.proc.poll() is None:
            self.proc.kill() if abrupt else self.proc.terminate()
            self.proc.wait(15)
        if self.handle:self.handle.close()

    def pending(self):
        if not self.db.exists():return []
        with sqlite3.connect(f'file:{self.db}?mode=ro',uri=True) as db:
            return db.execute('SELECT id,payload FROM outbox ORDER BY rowid').fetchall()

    def events(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def fresh(self,device='node_01'):
        data=json.loads(payload(device,random.Random(uuid.uuid4().int)))
        data['measurements']=dict(temperature_c=26.4,humidity_pct=61.5,pressure_hpa=1008.2) if device=='node_01' else dict(aqi=2,tvoc_ppb=140,eco2_ppm=710)
        return data

    def send(self,data):
        assert self.nodes[data['device_id']].publish('node/'+data['device_id']+'/data',json.dumps(data))=='FORWARDED_CONFIRMED'

    def workload(self,count):
        data=[self.fresh('node_01' if i%2==0 else 'node_02') for i in range(count)]
        for obj in data:self.send(obj);time.sleep(.12)
        self.sources.update({d['message_id']:d for d in data})
        return data

    def usage(self):
        pid=self.proc.pid
        fields=Path(f'/proc/{pid}/stat').read_text().split()
        status=Path(f'/proc/{pid}/status').read_text().splitlines()
        ios=dict(line.split(': ',1) for line in Path(f'/proc/{pid}/io').read_text().splitlines())
        return dict(cpu_seconds=(int(fields[13])+int(fields[14]))/os.sysconf('SC_CLK_TCK'),
                    rss_kib=int(next(x for x in status if x.startswith('VmRSS:')).split()[1]),
                    kernel_write_bytes=int(ios['write_bytes']), write_syscall_bytes=int(ios['wchar']))

    def measure(self,before,started):
        after=self.usage();duration=time.monotonic()-started
        return dict(duration_seconds=duration,cpu_percent_one_core=100*(after['cpu_seconds']-before['cpu_seconds'])/duration,
            rss_kib=after['rss_kib'],kernel_write_bytes=after['kernel_write_bytes']-before['kernel_write_bytes'],
            write_syscall_bytes=after['write_syscall_bytes']-before['write_syscall_bytes'],summary=self.summary())

    def stored(self,ids):
        current=rows()
        return current if set(ids)<={r['message_id'] for r in current} else None

    def execute(self):
        baseline=rows();self.save('baseline-influx.json',baseline)
        self.save('baseline-consumer.json',json.loads(compose('exec','-T','consumer','python','-m','server.status')))
        self.start()
        before=self.usage();started=time.monotonic();normal=self.workload(20)
        wait(lambda:self.summary().get('forwarded_confirmed')==20 and not self.pending())
        wait(lambda:self.stored([d['message_id'] for d in normal]))
        self.check('normal_delivery_20',self.measure(before,started))

        self.relay.offline();wait(lambda:self.summary().get('health',{}).get('status')=='degraded')
        before=self.usage();started=time.monotonic();offline=self.workload(12)
        wait(lambda:len(self.pending())==12);time.sleep(1.1)
        self.check('offline_queue_12',self.measure(before,started))
        retained=dict(self.pending());self.save('offline-payloads.json',retained)
        self.stop();self.start(False)
        assert dict(self.pending())==retained
        offline+=self.workload(4);wait(lambda:len(self.pending())==16)
        retained=dict(self.pending())
        self.check('graceful_restart_preserves_queue',{'pending':16,'exact_payloads_preserved':True})
        self.stop(True);self.start(False)
        assert dict(self.pending())==retained
        self.check('SIGKILL_recovery',{'pending':16,'exact_payloads_preserved':True})
        before=self.usage();started=time.monotonic();self.relay.enabled=True
        wait(lambda:not self.pending());drained=time.monotonic()-started
        wait(lambda:self.summary().get('outbox',{}).get('pending')==0 and self.summary().get('forwarded_confirmed')==16)
        wait(lambda:self.stored(retained))
        self.check('reconnect_drains_without_node_retry',dict(self.measure(before,started),queue_drain_seconds=drained,unique_ids=16))

        # Drop only responses on the established TLS stream. The Server receives
        # the publish, but this child cannot see PUBACK; Influx proves delivery.
        wait(lambda:self.summary().get('health',{}).get('status')=='ready')
        self.relay.drop_responses=True
        uncertain=self.fresh();self.send(uncertain);self.sources[uncertain['message_id']]=uncertain
        wait(lambda:self.stored([uncertain['message_id']]))
        wait(lambda:self.summary().get('forward_failed',0)>=2)
        assert len(self.pending())==1
        original=json.loads(self.pending()[0][1]);snapshot=self.summary()
        self.stop(True);self.relay.offline();self.relay.drop_responses=False;self.relay.enabled=True;self.start()
        wait(lambda:not self.pending())
        self.check('uncertain_PUBACK_republished_after_SIGKILL',{'id':uncertain['message_id'],'before_crash':snapshot,'after_restart':self.summary()})

        self.stop();self.relay.offline();self.configure(4);self.start(False)
        limited=self.workload(6)
        wait(lambda:self.summary().get('received')==6)
        assert len(self.pending())==4
        assert self.summary()['rejected_by_reason']=={'OUTBOX_FULL':2}
        with sqlite3.connect(self.db) as db:
            assert not db.execute('SELECT 1 FROM replay WHERE id IN (?,?)',tuple(d['message_id'] for d in limited[4:])).fetchall()
        self.check('capacity_refusal',self.summary())
        self.relay.enabled=True;wait(lambda:not self.pending())
        for obj in limited[4:]:self.send(obj);time.sleep(.22)
        wait(lambda:not self.pending() and self.summary().get('accepted')==6)
        self.check('capacity_recovery_refused_ids_not_replay_blocked',{'accepted_after_space_returned':2})

        # Repeat one accepted UUID in both cases. No second logical acceptance.
        self.send(limited[0]);duplicate=dict(limited[0],message_id=limited[0]['message_id'].upper());self.send(duplicate)
        wait(lambda:self.summary().get('rejected_by_reason',{}).get('REPLAY_DETECTED')==2)
        current=wait(lambda:self.stored(self.sources))
        assert set(map(canonical,baseline))<=set(map(canonical,current))
        own=[r for r in current if r['message_id'] in self.sources]
        captures={}
        for item in self.capture:
            obj=json.loads(item['raw']);mid=obj['message_id'].lower()
            if mid not in self.sources:continue
            assert item['qos']==1 and not item['retain']
            assert set(obj)=={'gateway_id','device_id','message_id','timestamp','processed_at','measurements'}
            assert all(obj[k]==v for k,v in self.sources[mid].items())
            if mid in captures:assert captures[mid]==obj
            captures[mid]=obj
        assert set(captures)==set(self.sources)
        assert captures[uncertain['message_id']]==original
        for mid,obj in captures.items():
            point=[r for r in own if r['message_id']==mid]
            assert len(point)==len(obj['measurements'])+3==6
            values={r['_field']:r['_value'] for r in point}
            assert values['processed_at']==obj['processed_at']
            assert values['source_timestamp']==obj['timestamp']
            assert values['source_message_id']==obj['message_id']
            for row in point:
                assert row['device_id']==obj['device_id']
                assert base64.urlsafe_b64decode(row['gateway_id'][4:]).decode()==obj['gateway_id']
                assert datetime.fromisoformat(row['_time'])==datetime.fromisoformat(obj['timestamp'])
            for k,v in obj['measurements'].items():assert float(values[k])==v
        copies=Counter(json.loads(m['raw'])['message_id'].lower() for m in self.capture)
        assert all(copies[mid]==(2 if mid==uncertain['message_id'] else 1) for mid in self.sources)
        self.check('Influx_unique_ids_exact_contract_baseline_preserved',{'new_unique_ids':len(self.sources),'new_field_rows':len(own),'old_field_rows_unchanged':len(baseline),'uncertain_message_copies':2})

        assert grafana('/api/datasources/uid/thesis-influx/health')['status']=='OK'
        dashboard=grafana('/api/dashboards/uid/iot-thesis')
        queries=[{**p['targets'][0],'refId':str(p['id']),'intervalMs':1000,'maxDataPoints':200} for p in dashboard['dashboard']['panels']]
        now=int(time.time()*1000)
        response=grafana('/api/ds/query',{'queries':queries,'from':str(now-900000),'to':str(now+1000)})
        assert len(response['results'])==17
        for value in response['results'].values():
            assert not value.get('error') and any(v for f in value.get('frames',[]) for v in f.get('data',{}).get('values',[]))
        self.check('Grafana_datasource_and_panels',{'queries_with_data':17})
        self.save('grafana-query-results.json',response);self.save('stored-influx.json',own)
        expected_total=len({r['message_id'] for r in current})
        status=wait(lambda:(s if (s:=json.loads(compose('exec','-T','consumer','python','-m','server.status')))['delivered']==expected_total and s['pending']==0 else None))
        self.save('final-consumer.json',status)
        self.check('consumer_durable_inbox_drained',status)
        self.save('source-messages.json',self.sources);self.save('forwarded-mqtt.json',self.capture);self.save('gateway-events.json',self.events())
        counts=Counter()
        for event in self.events():counts[event['reason_code']]+=event.get('count',1)
        self.result.update(outcome='PASS',counts=dict(counts),unique_stored=len(self.sources),final_pending=len(self.pending()))

    def close(self):
        self.stop();self.relay.close()
        for client in self.clients:client.close()
        self.save('result.json',self.result)


def main():
    os.chdir(ROOT)
    # Back up the live production DB again immediately before disruption.
    backup=ROOT/'.local/backups'/('m03-pre-live-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True,mode=0o700)
    with sqlite3.connect('file:.local/state/replay.sqlite3?mode=ro',uri=True) as source,sqlite3.connect(backup/'replay.sqlite3') as target:
        source.backup(target);assert target.execute('PRAGMA integrity_check').fetchone()==('ok',)
    command(['systemctl','--user','stop','simugw-processing'])
    run=None
    try:
        run=Run();run.execute()
    except BaseException as exc:
        if run:run.result.update(outcome='FAIL',failure_type=type(exc).__name__)
        raise
    finally:
        if run:run.close();print(json.dumps({'outcome':run.result['outcome'],'evidence':str(run.out)}),flush=True)
        command(['systemctl','--user','start','simugw-processing'])


if __name__=='__main__':main()
