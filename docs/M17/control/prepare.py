"""Prepare isolated copies under DATN-evidence/M17-2. No checkout or production edits."""
import hashlib
import inspect
import io
import json
import re
import shutil
import sys
import tarfile
from pathlib import Path

from overlay import controlled, change, sha, timed

ROOT = Path(__file__).resolve().parents[3]
LAB = ROOT.parent / "DATN-evidence/M17-2"
PREVIOUS = LAB.parent / "M15-Lite/live99"
TOOLS = LAB / "tools"
sys.path.insert(0,str(TOOLS))
import provenance

GATEWAY = Path("Gateway/src/gateway")
SERVER = Path("Server/server")


def write(rel, value):
    file = LAB / rel
    file.parent.mkdir(parents=True,exist_ok=True)
    if file.suffix == ".py":
        compile(value,str(file),"exec")
    file.write_text(value)


def manifest(tree):
    return {str(p.relative_to(tree)):sha(p.read_bytes()) for p in sorted(tree.rglob("*")) if p.is_file()}


def build():
    assert not (LAB/"RUNNING").exists()
    for name in ["tools","source-provenance.json","candidate.diff"]:
        original = PREVIOUS/name
        if original.is_file():
            assert original.read_bytes()==(LAB/name).read_bytes()
    info = provenance.verify_image_sources()
    assert provenance.BASE==PREVIOUS/"base"
    for model,variant in [('common','M1'),('m1','M1'),('m2','M2')]:
        source=Path(info[variant]['workspace'])
        transform=controlled if model=='common' else timed
        modules=(['__main__','raw_forward','processing','outbox'] if model=='common' else ['delivery','mqtt'])
        for module in modules:
            file=source/GATEWAY/(module+'.py')
            code=transform(file.name,file.read_text())
            if module=='raw_forward':
                code=change(code,'("experiment/gw_01/raw" if args.mode == "m0" else "gateway/forward")',
                            '"experiment/gw_01/raw"')
            write(f"{model}/src/gateway/{file.name}",code)
        if model=='common':
            for module in ['raw_consumer','consumer']:
                file = source/SERVER/(module+'.py')
                write(f"common/server/{file.name}",transform(file.name,file.read_text()))
        dest=LAB/model
        (LAB/(model+'.json')).write_text(json.dumps(manifest(dest),sort_keys=True,indent=2))
    # The provisioning profile grants just one isolated topic to both test paths.
    provision=(provenance.BASE/"experiments/m10/provision.py").read_text()
    raw='topic = "experiment/gw_01/raw"'
    write("tools/control_provision.py",change(provision,raw+' if args.mode == "m0" else "gateway/forward"',raw))
    runner=(PREVIOUS/"tools/runner.py").read_text()
    runner=change(runner,'assert row["model"]=="m1" and row["experiment_variant"] in ("M1","M2")',
                  'assert row["model"] in ("m0","m1") and row["experiment_variant"] in ("M1","M2")')
    runner=change(runner,'command(provision)','''if self.row["group"] == "composition":
            provision[1] = TOOLS/"control_provision.py"
        command(provision)''')
    runner=change(runner,'self.stack_started=True','''if self.row["group"] == "composition":
            mount=self.e/"control.yaml"
            files=sorted((TOOLS.parent/"common/server").glob("*.py"))
            mount.write_text("services:\\n  consumer:\\n    volumes:\\n"+"".join(
                f"      - {p}:/app/server/{p.name}:ro\\n" for p in files))
            self.compose.extend(["-f",mount])
        self.stack_started=True''')
    runner=change(runner,'self.verify_hashes(self.source["package_sha256"],"package")',
                  '''self.verify_hashes(self.source["package_sha256"],"package")
        from extensions import install
        self.source=install(self,consumer_id)''')
    runner=change(runner,"config['server_mqtt']['topic']!='gateway/forward'",
                  """config['server_mqtt']['topic']!=('experiment/gw_01/raw' if self.row["group"]=="composition" else 'gateway/forward')""")
    runner=change(runner,'("core.json",TOOLS/"core.json")','("counters.py",TOOLS/"counters.py"),("core.json",TOOLS/"core.json")')


    runner=re.sub(r'EPOCH="[^"]+"','EPOCH="m172"',runner)


    write('tools/runner.py',runner)
    monitor=(PREVIOUS/'tools/pi_monitor.py').read_text()
    monitor=change(monitor,'if counter%5==0:',"""from counters import snapshot as accounting
    data["accounting"]=accounting(text(cgroup/"cgroup.procs").split())
    if counter%1==0:""")
    write("tools/pi_monitor.py",monitor)
    analysis=(PREVIOUS/'tools/analyze.py').read_text()
    analysis=change(analysis,'if config["model"]=="m0" else "gateway/forward"',
                    'if config["group"]=="composition" else "gateway/forward"')
    write('tools/analyze.py',analysis)
    shutil.copyfile(Path(__file__).with_name('overlay.py'), TOOLS/'overlay.py')
    write('tools/results.py',(PREVIOUS/'tools/results.py').read_text())
    for name in ('inventory','counters','extensions','protocol','mechanism'):
        src=Path(__file__).with_name(name+'.py')
        if src.exists():
            shutil.copyfile(src,TOOLS/src.name)
    patches={str(p.relative_to(LAB)):sha(p.read_bytes()) for p in TOOLS.iterdir()
             if p.is_file() and (not (PREVIOUS/'tools'/p.name).exists()
              or p.read_bytes()!=(PREVIOUS/'tools'/p.name).read_bytes())}
    (LAB/'instrumentation.json').write_text(json.dumps(patches,sort_keys=True,indent=2))


if __name__=='__main__':
    build()
