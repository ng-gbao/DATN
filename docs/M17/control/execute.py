"""Single-pass controller for the six approved M17.2 rows. No automatic retries."""
import fcntl
import subprocess
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path

root=Path(__file__).resolve().parents[4]/"DATN-evidence/M17-2"
sys.path.insert(0,str(root/"tools"))
import runner as r
from provenance import verify_image_sources
from analyze import lines, obj, clock_uncertainty
from verify_run import verify
from results import reconcile
from inventory import check
from extensions import begin, finish, scoped_cleanup
from protocol import certify, match

def inspect(e, row):
    validation=verify(e)
    r.write_execution(e/'verification.json',validation)
    assert validation['verified'],validation['issues']
    assert not obj(e/'gateway-preserved-pending.json')['pending']
    assert max(sum(clock_uncertainty(e/f'clock-{host}-{stage}.txt') for host in ('ubuntu','pi'))
               for stage in ('before','during','after'))<250
    details={}
    if row['group']=='sweep':
        details['second_verifier']=reconcile(e)
        assert details['second_verifier']['status']=='PASS'
    details.update(certify(e))
    return details


def launch(row, n):
    e=root/'evidence'/row['id']
    if e.exists():
        raise RuntimeError("Attempt directory exists, never reuse a serial")
    e.mkdir(mode=0o700,exist_ok=False)
    run=r.Run(row,e,n,1,'m172')
    errors=[]
    status=dict(row,run_id=run.run,planned_id=row["id"],result="IN PROGRESS",start_ns=time.time_ns())
    def store():
        r.write_execution(e/'execution.json',status)
    store()
    assert not run.runtime.exists()
    assert not r.output(['docker','ps','-aq','--filter',f'label=com.docker.compose.project={run.unit}']).strip()
    assert not r.output(['docker','volume','ls','-q','--filter',f'label=com.docker.compose.project={run.unit}']).strip()
    r.remote("test ! -e "+run.pi_path)
    errors=[]
    print("SETUP",row["id"],flush=True)
    try:
        try:
            run.setup()
            begin(run)
            run.publish()
            status['result']='COMPLETED'
        except Exception as ex:
            status.update(result='ABORTED',issue=repr(ex))
        finally:
            finish(run)
            try:
                errors=run.collect(status['result']!='COMPLETED')
            except Exception as ex:
                errors=[repr(ex)]
            status.update(collection_errors=errors,stop_ns=time.time_ns(),unsafe=run.unsafe)
            if errors or run.unsafe or r.STOP.is_set():
                status.update(result="ABORTED",fault=r.STOP_REASON)
            store()
        assert status['result']=='COMPLETED'
        print("ARCHIVED",row["id"],flush=True)
        proof=inspect(e,row)
        if n%2==0:
            other=root/'evidence'/rows[n-2]['id']
            proof.update(match(other,e))
        r.write_execution(e/'independent-verification.json',dict(proof,status="PASS"))
        print("PASS",row["id"],round((status["stop_ns"]-status["start_ns"])/1e9,2),flush=True)
    except Exception as error:
        failure=e/'independent-verification.json'
        if not failure.exists():
            r.write_execution(failure,dict(status="FAIL",error=repr(error)))
        print("HOLD",row['id'],type(error).__name__,flush=True)
        raise
    finally:
        if run.runtime.exists() and (not run.pi_started or ((e/"gateway-preserved.sqlite3").is_file() and not errors)):
            scoped_cleanup(run)


if __name__=='__main__':
    final_only=sys.argv[1:]==["--finish-06"]
    remaining=final_only or sys.argv[1:]==["--finish-05-06"]
    if not __debug__ or not (remaining or sys.argv[1:]==['--approved-six']):
        raise SystemExit("Expected --approved-six and Python assertions")
    os.umask(0o077)
    rows=obj(root/"experiment-matrix.json")
    assert len(rows)==6 and r.TOOLS.parent==root
    assert root.name=="M17-2" and (root/"RUNNING").exists()==remaining
    start=6 if final_only else 5 if remaining else 1
    for serial,x in enumerate(rows,1):
        e=root/'evidence'/x["id"]
        assert e.exists()==(serial<start)
        if serial<start:
            assert obj(e/'execution.json')['result']=='COMPLETED'
            assert obj(e/'verification.json')['verified']
            assert lines(e/'phases.jsonl')[-1]['event']=='isolated_cleanup_verified'
            assert obj(e/'adjudication-v2.json')['status']=='PASS'
    assert not r.output(["docker","network","ls","--filter","name=datn-m10-m11-m172-","-q"]).strip()
    assert not r.output(["docker","volume","ls","--filter","name=datn-m10-m11-m172-","-q"]).strip()
    assert (root/"CONTINUATION").exists()==final_only
    assert r.PI==r.SSH_HOST and r.SERVER in r.output(["ip","-o","-4","addr"])
    matrix=obj(root/"evidence/tests/oracle.json")
    assert {x["id"] for x in rows}==set(matrix)
    proof=verify_image_sources()
    assert r.output(["git","rev-parse","HEAD"]).strip()==proof["M1"]["commit"]
    assert not r.output(["docker","ps","-q","--filter","name=datn-m10-"]).strip()
    for sig in (signal.SIGINT,signal.SIGTERM):
        signal.signal(sig,lambda signum,frame:r.request_stop(f"Signal {signum}"))
    with Path("/tmp/datn-m11-physical-runner.lock").open("a") as guard:
        fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert sum(p.name[:2].isdigit() for p in (root/'evidence').iterdir())==start-1
        marker="FINAL_SERIAL" if final_only else "CONTINUATION" if remaining else "RUNNING"
        (root/marker).touch(exist_ok=False)
        watch=threading.Thread(target=r.production_watch,args=(root,),daemon=True)
        watch.start()
        try:
            assert r.PRODUCTION_CHECKED.wait(12) and not r.STOP.is_set()
            check(root/("evidence/preflight/last" if final_only else "evidence/preflight/scheduler" if remaining else "evidence/preflight/armed"))
            for n,row in enumerate(rows,1):
                if n<start:
                    continue
                if r.STOP.is_set():
                    raise RuntimeError("Safety interlock")
                launch(row,n)
        finally:
            r.request_stop("M17.2 controller closed")
            watch.join(timeout=12)
            check(root/("evidence/postflight-final" if final_only else "evidence/postflight-scheduler" if remaining else "evidence/postflight"))
