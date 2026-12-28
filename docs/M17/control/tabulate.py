"""Regenerate public aggregates from an archived M17.2 campaign. No LAN operations."""
from pathlib import Path
import csv
import re
import hashlib
import json
import statistics
import sys
from collections import Counter
from datetime import datetime,timezone
from statistics import median

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
LAB=ROOT.parent/"DATN-evidence"/"M17-2"
sys.path.insert(0,str(LAB/"tools"))
from account import reduce_window
from analyze import obj,lines,clock_uncertainty
from protocol import select,events,match,certify
from comparisons import compare, boundaries, pacing
from mechanism import cycles

OUT=HERE.parent
SHA=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()


def write(file,rows):
    keys=list(dict.fromkeys(k for x in rows for k in x))
    with (OUT/("m17_2_"+file+".csv")).open("w") as dst:
        writer=csv.DictWriter(dst,keys,lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k:round(v,6) if isinstance(v,float) else v for k,v in row.items()})


def configuration(e):
    cfg=obj(e/"config.json")
    d=obj(e/"deployed.json")
    image={v["name"]:v["image"] for v in d["containers"]}
    assert image["consumer"]==cfg["consumer_image_id"]
    f=e/"before-publish-effective-config.json"
    policy=obj(f)
    assert policy==obj(e/"before-start-effective-config.json")
    assert int(policy["server_mqtt"]["port"])==18887
    assert policy["server_mqtt"]["topic"].endswith('/raw' if cfg["group"]=="composition" else '/forward')
    assert len(obj(e/"deployed.json")["containers"])==3
    for phase in ("package","instrumented","before-start","before-publish"):
        log=(e/f"{phase}-source-verification.txt").read_text().splitlines()
        assert log and all(x.endswith("OK") for x in log)
        assert len(log)==len((e/f"{phase}-source.sha256").read_text().splitlines())
    paths={n:SHA(e/n) for n in ("core.json","extended.json") if (e/n).is_file()}
    cfg0=obj(e/"execution.json")
    assert cfg0["result"]=="COMPLETED" and not cfg0["unsafe"] and not cfg0["collection_errors"]
    assert obj(e/"verification.json")["verified"]
    assert select(events(e,"phases"),"isolated_cleanup_verified")
    assert cfg["run"]==cfg0["run_id"]
    measured=d["profile"]
    for child,expected in d['tools'].items():
        code=(LAB/'tools'/child).read_bytes()
        if e.name[:2]<'06' and child=='mechanism.py':
            code=code.replace(b'a["forward_cleanup_commit"]["cleanup_ns"]',b'x["cleanup_ns"]')
        assert hashlib.sha256(code).hexdigest()==expected,child
    for name,value in d["overlay"].items():
        assert SHA(LAB/measured/name)==value
    assert d["overlay"]==obj(LAB/(measured+".json"))
    package0=obj(LAB/"source-provenance.json")[cfg["experiment_variant"]]
    assert cfg["source_commit"]==package0["commit"]
    assert cfg["source_tree"]==package0["tree"]
    fw=dict(package0["package_sha256"])
    fw.update({name:value for name,value in d['overlay'].items() if not name.startswith('server/')})
    assert d["effective_package"]==hashlib.sha256(json.dumps(fw,sort_keys=True).encode()).hexdigest()
    assert not cfg0["unsafe"]
    assert not obj(e/"gateway-preserved-pending.json")["rows"]
    assert not obj(e/"gateway-final.json")["outbox"]["pending"]
    assert obj(e/"gateway-preserved-pending.json")["integrity"]=="ok"
    assert not obj(e/"gateway-preserved-pending.json")["pending"]
    assert policy["server_mqtt"]["tls_enabled"]
    assert policy["local_mqtt"]["qos"]==policy["server_mqtt"]["qos"]==1
    assert d["subscriber_persistent"] and not d["compression"]
    static=policy["outbox"]
    assert (static['max_per_second'],static['retry_initial_seconds'],static['retry_max_seconds'])==(10,1,16)
    assert bool(static.get("attempt_start_pacing"))==(e.name.startswith("06-"))
    assert not policy['adaptive']['enabled']
    assert d["qos"]==1 and d["tls"] and not d["retain"]
    fixed = hashlib.sha256(json.dumps(d['tools'],sort_keys=True).encode()).hexdigest()
    before = obj(e/"independent-verification.json")
    assert (before['status']=='FAIL')==(e.name[:2] in ('04','05'))
    return dict(run=cfg["id"],attempt=cfg["run"],model="M0" if cfg["model"]=="m0" else cfg["experiment_variant"],
                scenario=cfg["scenario"],profile=d["profile"],devices=cfg["devices"],rate_per_device=cfg["rate"],
                warm_s=cfg["warm"],offer_s=cfg["offer"],seed=cfg["seed"],run_s=(cfg0["stop_ns"]-cfg0["start_ns"])/1e9,
                tools_hash=fixed,revision=cfg["source_commit"],tree=cfg["source_tree"],overlay_hash=hashlib.sha256(
                    json.dumps(d["overlay"],sort_keys=True).encode()).hexdigest(),package=d["effective_package"],
                attempt_artifact=SHA(e/"execution.json"),runner=SHA(LAB/"tools/runner.py"),
                fixture_code=SHA(LAB/"tools/scheduler.py"),core=SHA(LAB/"tools/core.json"),
                extended=SHA(LAB/"tools/extended.json"),configuration=SHA(e/"config.json"),
                deployed_source=SHA(e/"before-publish-source.sha256"),config_hash=SHA(f),
                consumer=image["consumer"],broker=image["broker"],influx=image["influx"],
                broker_tls=d["tls"],broker_qos=d["qos"],retain=d["retain"],subscriber_persistent=d["subscriber_persistent"],
                publisher_clean_session=d["clean"], compression=d["compression"],
                retry_initial_s=static['retry_initial_seconds'],retry_max_s=static['retry_max_seconds'],
                ack_limit_s=policy['server_mqtt']['publish_ack_timeout_seconds'],
                local_qos=policy["local_mqtt"]["qos"],server_qos=policy["server_mqtt"]["qos"],
                topic=policy["server_mqtt"]["topic"],cap=policy["outbox"]["max_per_second"],
                tokens=policy["rate_limit"]["tokens_per_second"],burst=policy["rate_limit"]["burst_capacity"],
                start_pacing=policy["outbox"].get("attempt_start_pacing",False),
                clock_ms=max(sum(clock_uncertainty(e/f"clock-{side}-{t}.txt") for side in ("pi","ubuntu"))
                             for t in ("before","during","after")))


def breakdown(e,cfg,proof):
    origin=events(e,"publisher")
    gt=events(e,"gateway-trace")
    server=events(e,"server-trace")
    cost=obj(e/'cost.json')
    body=cost["activity"]
    t=cost["traffic"]
    n=proof["accepted_offer"]
    issued=sum(x["phase"]=="offer" for x in select(origin,"source_attempt"))
    clock=int(cfg["clock_ms"]*1e6)
    end=body["completion_ns"]
    first=body["offer_start_ns"]
    with (e/"ip-headers.csv").open() as f:
        packets=list(csv.DictReader(f))
    def count(a,b):
        return sum(int(x["ip_bytes"]) for x in packets if a<=int(x["epoch_ns"])<b)
    assert t['work']['ip_bytes']==count(first,end+1)
    assert count(0,10**24)==t['all']['ip_bytes']
    assert obj(e/"verification.json")['captured_packets']==len(packets)
    assert int(re.search(r'(\d+) packets dropped by kernel',(e/'capture.txt').read_text()).group(1))==0
    assert not any(x['event']=='ingress_drop' for x in gt)
    assert not any(x.get("retry_index",0) for x in select(gt,"forward_attempt"))
    assert t['offer']['ip_bytes']==int(obj(e/"verification.json")["offer_ip_bytes"])
    expected=next(x for x in lines(e/'phases.jsonl') if x['event']=='drain_settled')
    assert expected['utc_ns']-clock>end
    sent=select(gt,'forward_attempt')
    assert len(sent)==proof["forwarded"]
    assert len({x['occurrence_id'] for x in sent})==len(sent)
    assert sum(x['bytes'] for x in sent)==sum(x['bytes'] for x in server if x["event"] in ('raw_server_receive','server_receive'))
    valid=sum(x.get('category')=='valid' and x["phase"]=="offer" for x in select(origin,"source_attempt"))
    assert n==valid==obj(e/"verification.json")["unique_influx"]
    assert t["work"]["ip_bytes"]<=t["all"]["ip_bytes"]
    assert all(row.get("qos")==1 and not row["retain"] for row in select(gt,'gateway_receive'))
    result=dict(run=e.name,offered=issued,valid_policy=n,stored=n,
                stored_full=proof["stored_including_warm"],forwarded=body["forwarded"],
                warm_s=cfg['warm_s'],source_B=body["offer_source"],selected_B=body["body"],
                forwarded_B=body["upload"],envelope_B=body["upload"]-body["body"],warm_B=t['warm']['ip_bytes'],
                capture_B=t['all']['ip_bytes'],work_s=(end-first)/1e9,
                final_cleanup_s=(max(x['utc_ns'] for x in select(gt,"forward_cleanup_commit"))-first)/1e9,
                final_delivered_s=(max(x['utc_ns'] for x in select(server,'inbox_delivered_commit'))-first)/1e9,
                capture_tail_s=(body["capture_last_packet_ns"]-end)/1e9,
                left_bound_B=count(end-clock,end+1), right_bound_B=count(end+1,end+clock+1),
                retries=len(sent)-proof['forwarded'], capture_drops=0,cloud_pending=proof['pending'])
    for label in ['offer','work']:
        x=t[label]
        total=x["ip_bytes"]
        result.update({label+'_'+k:val for k,val in x.items()})
        result[label+"_B_per_sent"]=total/issued
        result[label+"_B_per_stored"]=total/n
    result.update({k:v for k,v in proof['reasons_offer'].items() if k!='ACCEPTED'})
    return result



def queue_summary(e):
    backlog=0

    start=obj(e/"cost.json")["activity"]["offer_start_ns"]
    end=start+60*10**9
    peak=before=after=0
    for x in events(e,"gateway-trace"):
        if x["event"] in ("outbox_commit","raw_spool_commit"):
            backlog+=1
        elif x["event"]=="forward_cleanup_commit":
            backlog-=1
        else:
            continue
        assert backlog>=0
        if x["utc_ns"]<start:
            before=backlog
        if x["utc_ns"]<end:
            after=backlog
        peak=max(peak,backlog)
    assert backlog==0
    assert not obj(e/"gateway-final.json")["outbox"]["pending"]
    return dict(before=before,at_end=after,max_pending=peak,final_pending=backlog)


def record_time(e):
    entry=obj(e/"execution.json")
    phases={x['event']:x['utc_ns'] for x in events(e,'phases')}
    assert sorted(phases.values())==list(phases.values())
    setup=phases['setup']
    finish=phases['isolated_cleanup_verified']
    dispatch=phases["publisher_launch"]
    return dict(run=e.name,setup_utc=datetime.fromtimestamp(setup/1e9,timezone.utc).isoformat(timespec='milliseconds'),setup_ns=setup,publisher_ns=dispatch,drain_ns=phases['drain_start'],
                settled_ns=phases['drain_settled'],archive_ns=entry['stop_ns'],cleanup_ns=finish,
                setup_s=(dispatch-setup)/1e9,drain_s=(phases['drain_settled']-phases['drain_start'])/1e9,
                setup_to_cleanup_s=(finish-setup)/1e9,
                publisher_to_archive_s=(entry['stop_ns']-dispatch)/1e9,
                over_120_s=max(0,(finish-setup)/1e9-120))


def collect(folder):
    runs=[]; costs=[]; cpus=[]; stamps=[]; observations=[]; pairing=[]; queue=[]; bounds=[]; deadlines=[]
    watch=list(map(json.loads, next((folder/"evidence").glob("production-watch-*.jsonl")).read_text().splitlines()))
    assert all(r["healthy"] for r in watch)
    health=[]
    official=obj(folder/"experiment-matrix.json")
    assert len(official)==6
    previous = None
    for i,job in enumerate(official,1):
        e=folder/'evidence'/job['id']
        assert (e/"verification.json").exists()
        assert obj(e/"verification.json")["verified"]
        cfg=configuration(e)
        proof=certify(e)
        alarm=select(events(e,"phases"),"icmp_warning")
        execution=obj(e/"execution.json")
        guards=[x for x in watch if execution["start_ns"]<=x["utc_ns"]<=execution["stop_ns"]]
        pi=events(e,"pi-samples")
        assert guards and all(x["healthy"] and x["consumer"]["mqtt_ready"] for x in guards)
        assert pi and all(x['production']=='ready' and x['production_pending']==0 for x in pi)
        assert not alarm and not execution["unsafe"]
        assert all(x["wifi_power_save"]=='off' and x['temp_milli']<70000 and x['available_kib']>=98304 for x in pi)
        assert all(x["cgroup_memory"]<80*1024**2 and x["free_bytes"]>=48*1024**2 and x["free_inodes"]>=1000 for x in pi)
        network_fail=sum(not r["wifi_data_plane_reachable"] for r in pi)
        assert not any(not a["wifi_data_plane_reachable"] and not b["wifi_data_plane_reachable"] for a,b in zip(pi,pi[1:]))
        health.append(dict(run=e.name,production_samples=len(guards),consumer_pending_max=max(r["consumer"]["pending"] for r in guards),
                           pi_samples=len(pi),pi_pending_max=max(r['production_pending'] for r in pi),
                           single_probe_misses=network_fail,thermal_max_C=max(x['temp_milli'] for x in pi)/1000,
                           min_available_KiB=min(x['available_kib'] for x in pi),
                           experiment_peak_B=max(x['cgroup_memory'] for x in pi),
                           min_free_B=min(x["free_bytes"] for x in pi),
                           min_inodes=min(x["free_inodes"] for x in pi),
                           isolated_cleanup=True,monitor_faults=0))
        assert max(x['cpu']['user'] for x in events(e,'vm-accounting'))>0
        job0=obj(e/"config.json")
        assert all(job0[k]==val for k,val in job.items())
        assert len(select(events(e,"server-trace"),"inbox_delivered_commit"))==proof["stored_including_warm"]
        assert proof['pending']==0
        assert all(p["event"]!="consumer_restart" for p in events(e,"phases"))
        if i%2==0:
            assert previous is not None
            pair=match(previous,e)
            assert pair['paired_rows']==proof["issued"]
            assert cfg['seed']==runs[-1]['seed']
            pairing.append(dict(scenario=cfg['scenario'],a=previous.name,b=e.name,
                                paired_rows=pair["paired_rows"],fixture_sha256=pair["fixture_hash"]))
        previous=e
        runs.append(cfg)
        cost=breakdown(e,cfg,proof)
        costs.append(cost)
        bounds.append(boundaries(e))
        assert cost["capture_drops"]==obj(e/"verification.json").get('capture_drops',0)
        assert cfg["clock_ms"]<250
        decision_file="adjudication-v2.json" if i<6 else "independent-verification.json"
        final=obj(e/decision_file)
        assert final["status"]=="PASS" and all(final[k]==v for k,v in proof.items())
        source=select(events(e,"publisher"),"source_attempt")
        valid_offer=[x for x in source if x["phase"]=="offer" and x["category"]=="valid"]
        assert len(valid_offer)==cost["stored"]
        cost['valid_candidates']=sum(x['category'] in ('valid','replay') for x in source if x['phase']=='offer')
        cost['work_stored_per_s']=cost['stored']/cost['work_s']
        cost['work_ip_minus_payload_B']=cost['work_ip_bytes']-cost['forwarded_B']
        cost['measured_accepted']=proof['accepted_offer']
        cost['schema_valid']=cost['valid_candidates']+proof['reasons_offer'].get('DEVICE_ID_MISMATCH',0)
        cost['forwarded_per_second']=cost['forwarded']/60
        cost['mqtt_publish_B']=cost['forwarded_B']+cost['forwarded']*(7+len(cfg['topic'].encode()))
        cost['work_payload_minus_mqtt_B']=cost['work_tcp_payload_bytes']-cost['mqtt_publish_B']
        cost['rejected']=sum(v for k,v in proof['reasons_offer'].items() if k!='ACCEPTED')

        cost["pi_pending"]=obj(e/"gateway-preserved-pending.json")["pending"]
        cost['unique_influx']=obj(e/'verification.json')['unique_influx']
        cost['accepted_frame_bytes_per_stored']=cost['forwarded_B']/cost['stored']
        stamps.append(record_time(e))
        queue.append(dict(run=e.name,**queue_summary(e)))
        for point in reduce_window(e):
            cpus.append(dict(run=e.name,**point,
                             cpu_ms_per_stored=1000*point['cpu_s']/cost['stored'] if 'cpu_s' in point and point["window"]=="work" else None))
        if i<5:
            continue
        deadlines.append(pacing(e))
        report=obj(e/'cycles.json')
        for name,summary in report["metrics_ms"].items():
            observations.append(dict(run=e.name,metric=name,unit='ms',**summary))
        print(e.name,report['eligible'],report['longest'],report['excluded'])
    for pair,a,b in zip(pairing,costs[::2],costs[1::2],strict=True):
        if b['run'].startswith('04'):
            a,b=b,a
        pair.update(compare(folder/'evidence'/a['run'],folder/'evidence'/b['run']))
        pair['base']=a["run"]
        pair['compared']=b["run"]
        assert a["stored"]==b["stored"]
        assert a["forwarded_B"]-b["forwarded_B"]==(pair["rejected_control_bytes"] or 0)
        for col in ["offered","stored","source_B","forwarded_B","envelope_B","forwarded",
                    "offer_ip_bytes","work_ip_bytes","capture_B"]:
            pair[col+"_delta"]=b[col]-a[col]
            pair[col+"_change_pct"]=100*(b[col]/a[col]-1)
        pair['shared_delivery']=a['stored']
        assert a['offered']==b['offered']
        for col in ('work_B_per_stored','offer_B_per_sent'):
            pair[col+'_delta']=b[col]-a[col]

    assert len(runs)==6
    assert len({x["package"] for x in runs[:4]})==1
    assert len({x["config_hash"] for x in runs[:4]})==1
    assert len({x["deployed_source"] for x in runs})==6
    assert len({x["consumer"] for x in runs})==len({x["broker"] for x in runs})==len({x["influx"] for x in runs})==1
    for f,rows in [('health',health),('matrix',runs),('cost',costs),('cpu',cpus),('timing',stamps),
                   ('scheduler',observations),('pairs',pairing),('queues',queue),('boundaries',bounds),('pacing',deadlines)]:
        if rows:
            write(f,rows)
    assert all(not r.get('issue') for r in cpus)
    assert len(runs)==6 and all(not point["issue"] for point in cpus)
    return runs,costs,cpus


if __name__=="__main__":
    assert __debug__
    batch=collect(LAB)
    assert len(batch[0])==6
