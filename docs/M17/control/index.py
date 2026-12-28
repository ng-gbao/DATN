"""Check sealed attempts and write a non-identifying index. Never publish source logs."""
import csv
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parents[3]
LAB=BASE.parent/'DATN-evidence/M17-2'
EV=LAB/'evidence'


def read(path):
    return json.loads(path.read_text())


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def check(row,root,serial):
    result=read(root/'execution.json')
    assert result['result']=='COMPLETED' and not result['unsafe'] and not result['collection_errors']
    check1=read(root/'verification.json')
    check2=read(root/'independent-verification.json')
    assert check1['verified'] and not check1['issues']
    final=read(root/'adjudication-v2.json') if serial<6 else check2
    held=serial in (4,5)
    assert (check2['status']=='FAIL')==held and final['status']=='PASS'
    for field in ("stored_including_warm","released","accepted_offer","pending"):
        if field in final:
            assert final[field]==check2.get(field,final[field])
    assert final['stored_including_warm']==final['accepted']
    assert final['pending']==0
    assert read(root/'gateway-preserved-pending.json')['pending']==0
    assert sum(x[3] for x in read(root/'inbox.json'))==final["accepted"]
    assert read(root/'gateway-final.json')['outbox']['pending']==0
    assert len([t for t in map(json.loads,open(root/'phases.jsonl')) if t['event']=='publisher_launch'])==1
    assert held or check2["status"]=="PASS"
    archive=read(root/'deployed.json')
    proof=read(root/'verification.json')
    assert abs(proof["observed_rate"]-int(row["devices"])*int(row["rate"]))<1e-6
    assert proof["verified"] and not proof['issues'] and proof["clock_bound_ms"]<250
    for trace in ['publisher.jsonl','gateway-trace.jsonl','gateway-trace.status.json']:
        actual=digest(root/trace)
        assert actual==(root/(trace+'.remote-sha256')).read_text().split()[0]
    a=read(root/'before-publish-effective-config.json')
    assert a['server_mqtt']['qos']==1 and a["server_mqtt"]["tls_enabled"]
    assert (root/'capture-command.txt').read_text().strip().endswith('port 18887')
    assert 'wlan0' in (root/'capture.txt').read_text()
    assert '0 packets dropped by kernel' in (root/'capture.txt').read_text()
    return dict(run=root.name,attempt=result['run_id'],execution=result['result'],
                legacy_verifier="PASS",initial_secondary="HOLD" if held else "PASS",
                exception={4:"non_utf8_fixture",5:"cleanup_key_location"}.get(serial,""),
                adjudication="PASS",disposition='VERIFIED',physical_retries=0,
                offer_expected=proof['offered'],confirmed_full=final['forwarded'],
                stored_full=final['accepted'],delivered_offer=proof['unique_influx'],
                command_sha256=digest(root/'capture-command.txt'),
                pcap_sha256=digest(root/'private.pcap'),proof_sha256=digest(root/'verification.json'),
                initial_check_sha256=digest(root/'independent-verification.json'),
                final_check_sha256=digest(root/('adjudication-v2.json' if serial<6 else 'independent-verification.json')),
                actual_profile_sha256=digest(root/'deployed.json'),
                analysis_at_start=archive['tools']['mechanism.py'])


def seal():
    matrix=read(LAB/'experiment-matrix.json')
    assert [p.name for p in sorted(EV.glob('0*'))]==[r['id'] for r in matrix]
    controls=[(EV/name).read_text().splitlines() for name in ('control.log','control-scheduler.log','control-final.log')]
    combined=sum(controls,[])
    assert len([x for x in combined if x.startswith('SETUP ')])==6
    assert len([x for x in combined if x.startswith('ARCHIVED ')])==6
    assert sum(x.startswith('HOLD ') for x in combined)==2
    for lab in ('armed','scheduler','last'):
        assert read(EV/'preflight'/lab/'inventory.json')['pi_pending']==0
    for loc in ('postflight','postflight-scheduler','postflight-final'):
        data=read(EV/loc/'inventory.json')
        assert not data['pi_pending'] and data['production']['healthy'] and not data['production']['consumer']['pending']
    index=[]
    history=[]
    for serial,job in enumerate(matrix,1):
        directory=EV/job['id']
        assert sum(x=='SETUP '+job['id'] for x in combined)==1
        info=check(job,directory,serial)
        index.append(info)
        history.append(dict(serial=serial,name=job['id'],checkpoint="VERIFIED",attempts=1,
                            verified=serial,remaining=len(matrix)-serial,hold=info["exception"]))
        recorded=EV/'checkpoints'/f"{serial:02}.json"
        recorded.parent.mkdir(mode=0o700,exist_ok=True)
        if recorded.exists():
            assert read(recorded)==history[-1]
        else:
            recorded.write_text(json.dumps(history[-1],indent=2))
    with (BASE/'docs/M17/m17_2_index.csv').open('w') as dst:
        writer=csv.DictWriter(dst,list(index[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(index)
    print('Verified',len(index),'Excluded',sum(x['disposition']!='VERIFIED' for x in index))
    summary=dict(checkpoint=history,unrun=[],repeated=[],aborted=[],invalid=[],
                 phases='M17.2 CLOSED. No live resume. No M17.3 performed.')
    (LAB/"SUMMARY.json").write_text(json.dumps(summary,indent=2))
    # Only private relative paths. Include intermediate verifier holds.
    files=sorted(p for p in LAB.rglob("*") if p.is_file() and p.name!='EVIDENCE.sha256'
                 and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts)
    assert all(not p.is_symlink() for p in files)
    raw="".join(f"{digest(p)}  {p.relative_to(LAB)}\n" for p in files).encode()
    dst=LAB/'EVIDENCE.sha256'
    if dst.exists():
        assert dst.read_bytes()==raw
    else:
        dst.write_bytes(raw)
    print(len(files),digest(dst))


if __name__=="__main__":
    if not __debug__:
        sys.exit("Python assertions required")
    seal()
