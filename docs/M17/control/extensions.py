"""Private M10/M15 harness extensions, scoped to a single isolated project."""
import hashlib
import io
import json
import os
import shutil
import tarfile
import threading
import time
from pathlib import Path

import runner as r
import shlex
from counters import snapshot
from analyze import clock_uncertainty
from overlay import sha

ROOT=r.TOOLS.parent


def install(run, consumer_id):
    profile="common" if run.row["group"]=="composition" else run.row["experiment_variant"].lower()
    hashes=json.loads((ROOT/(profile+".json")).read_text())
    source=dict(run.source)
    package=dict(source["package_sha256"])
    stream=io.BytesIO()
    with tarfile.open(fileobj=stream,mode="w") as archive:
        for name,value in hashes.items():
            f=ROOT/profile/name
            assert sha(f.read_bytes())==value
            if name.startswith("server/"):
                actual=r.output([*run.compose,"exec","-T","consumer","sha256sum","/app/"+name]).split()[0]
                assert actual==value
                continue
            assert name.startswith("src/gateway/") and name in package
            package[name]=value
            archive.add(f,arcname=name)
    assert run.pi_path=="/tmp/"+run.unit and run.run.startswith("m10-m11-m172-")
    r.remote(f"cd {run.pi_path} && test \"$(cat .m10-experiment)\" = {run.run} && tar -xf -",input=stream.getvalue())
    run.verify_hashes(package,"instrumented")
    source["package_sha256"]=package
    containers=[]
    run.observed_pids=[]
    for name in ("consumer","influx","broker"):
        cid=r.output([*run.compose,"ps","-q",name]).strip()
        assert cid and (name!="consumer" or cid==consumer_id)
        info=json.loads(r.output(["docker","inspect","--format",'[{{json .Image}},{{json .State.Pid}},{{json .Name}}]',cid]))
        assert info[2].startswith("/"+run.unit+"-") and int(info[1])>1
        run.observed_pids.append(info[1])
        containers.append(dict(name=name,image=info[0],pid=info[1]))
    meta=dict(containers=containers,profile=profile,overlay=hashes,
              effective_package=sha(json.dumps(package,sort_keys=True).encode()),
              instrumentation=json.loads((ROOT/"instrumentation.json").read_text()),
              tools={p.name:sha(p.read_bytes()) for p in sorted(r.TOOLS.glob("*"))
                     if p.suffix in {".py",".sh",".json"}},
              qos=1,tls=True,retain=False,compression=False,clean=True,subscriber_persistent=True)
    (run.e/"deployed.json").write_text(json.dumps(meta,indent=2))
    return source


def periodic(run):
    deadline=time.monotonic()
    with (run.e/"vm-accounting.jsonl").open("x") as out:
        while not run.account_stop.is_set():
            try:
                out.write(json.dumps(snapshot(run.observed_pids))+"\n")
                out.flush()
            except Exception:
                r.request_stop("Counter collection failed")
                raise
            deadline+=1
            run.account_stop.wait(max(0,deadline-time.monotonic()))


def begin(run):
    run.account_stop=threading.Event()
    run.account_thread=threading.Thread(target=periodic,args=(run,),daemon=True)
    run.account_thread.start()
    for side in ("pi","ubuntu"):
        assert clock_uncertainty(run.e/f"clock-{side}-before.txt") is not None
    assert sum(clock_uncertainty(run.e/f"clock-{side}-before.txt") for side in ("pi","ubuntu"))<250
    assert run.lastpi["production_pending"]==0 and run.lastpi["available_kib"]>=98304
    assert run.capture.poll() is None and run.monitor.poll() is None
    assert run.account_thread.is_alive()
    assert run.lastpi["temp_milli"]<70000
    assert run.lastpi["wifi_power_save"]=="off" and run.lastpi["wifi_data_plane_reachable"]
    assert run.lastpi["free_bytes"]>=48*1024**2 and run.lastpi["free_inodes"]>=1000
    assert run.lastpi["experiment"]["outbox"]["pending"]==0
    assert run.lastpi["experiment"]["health"]["status"]=="ready"
    assert run.server()["pending"]==0
    from inventory import ROOT
    assert not r.STOP.is_set() and ROOT==run.e.parent.parent
    cfg=json.loads((run.e/"config.json").read_text())
    assert int(cfg["rate"])*int(cfg["devices"])*int(cfg["offer"]) in (120,600)
    assert os.statvfs(run.e).f_bavail*os.statvfs(run.e).f_frsize>=2*1024**3


def finish(run):
    if hasattr(run,"account_stop"):
        run.account_stop.set()
        run.account_thread.join(3)


def scoped_cleanup(run):
    """Remove only the newly allocated, already archived experiment."""
    assert run.unit=="datn-"+run.run and run.run.startswith("m10-m11-m172-")
    assert run.runtime==Path("/tmp")/(run.unit+"-vm") and run.pi_path=="/tmp/"+run.unit
    assert (run.runtime/"pi/.m10-experiment").read_text().strip()==run.run
    if run.stack_started:
        run.run_compose("down","--volumes",timeout=40)
    assert not r.output(["docker","ps","-aq","--filter","label=com.docker.compose.project="+run.unit]).strip()
    assert not r.output(["docker","volume","ls","-q","--filter","label=com.docker.compose.project="+run.unit]).strip()
    status=r.output([*r.SSH,f"systemctl is-active {run.unit} || true"]).strip()
    assert status in ("inactive","failed","unknown")
    code="""from pathlib import Path
import shutil,sys
p=Path(sys.argv[1])
assert p==Path('/tmp')/('datn-'+sys.argv[2]) and not p.is_symlink()
if p.exists():
    assert (p/'.m10-experiment').read_text().strip()==sys.argv[2]
    shutil.rmtree(p)
"""
    r.remote("sudo -n python3 -c "+shlex.quote(code)+" "+run.pi_path+" "+run.run)
    shutil.rmtree(run.runtime)
    run.phase("isolated_cleanup_verified")
