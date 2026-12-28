"""Offline oracle from the exact publisher loop without making network connections."""
import collections
import json
import random
import runpy
import shutil
import sys
import tempfile
import textwrap
import time
import tomllib
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

from prepare import LAB, TOOLS, PREVIOUS, manifest
from overlay import sha

BASE=PREVIOUS/'base'
G=BASE/'Gateway'
run="m10-m11-m17-02-a1"
overlay=LAB/"evidence/tests/offline"
for sub,module in [(G/'src','gateway'),(BASE/'Server','server')]:
    dest=overlay/module
    shutil.copytree(sub/module,dest,dirs_exist_ok=True)
    for f in (LAB/'common'/('src/gateway' if module=='gateway' else module)).glob("*.py"):
        shutil.copyfile(f,dest/f.name)
sys.path.insert(0,str(overlay))
from gateway.raw_envelope import Arrival, encode, decode
from gateway.telemetry import dumps_forwarded
from gateway.source_validation import SourceValidation, utc
from server.validation import validate


def matrix():
    for n,model in enumerate(['m0','m1','m1','m0','m1','m2'],1):
        label = ['clean','clean','noisy','noisy','schedule','schedule'][n-1]
        yield dict(id=f"{n:02}-{model}-{label}",group="composition" if n<5 else "sweep",
                   scenario=label,model="m0" if model=="m0" else "m1",
                   experiment_variant="M2" if n==6 else "M1",trace="1",devices="1" if n<5 else "2",
                   valid="0.5" if n in [3,4] else "1",rate="2" if n<5 else "5",
                   warm="15",offer="60",idle="5",drain_max="45",rep="1",seed="20261117")


def fixture(cfg):
    code=(TOOLS/"scheduler.py").read_text()
    schedule=runpy.run_path(str(TOOLS/"scheduler.py"))["schedule"]
    build=code[code.index("    rng=random.Random"):code.index("    start=time.monotonic()+1")]
    body=code[code.index("            group=("):code.index("            source_id=")]
    module=textwrap.dedent(build)+"\nfor offset,phase,device,index in schedule(cfg):\n"+textwrap.indent(textwrap.dedent(body),"    ")+"    items.append((offset,phase,name,raw,category,identity))"
    values=dict(globals(),cfg=cfg,items=[],schedule=schedule)
    exec(module,values)
    return values["items"]


def verify(cfg):
    from gateway.processing import Processor
    from server.raw_consumer import Admission

    import copy
    import hashlib
    import os
    from gateway.trace import digest

    os.chdir(TOOLS)
    config=tomllib.loads((G/"config/common.toml").read_text())
    config["server_mqtt"]["ca_cert_path"]=None
    config["adaptive"]["enabled"]=False
    cfg0=copy.deepcopy(config)
    issues=Counter()
    normalized=[]
    data=fixture(cfg)
    os.chdir(G)
    with tempfile.TemporaryDirectory() as temp:
        directory=Path(temp)
        config["replay"]["sqlite_path"]=str(directory/"m1.db")
        config["logging"]["log_path"]=str(directory/"tests.jsonl")
        cfg0["replay"]["sqlite_path"]=str(directory/"m0.db")
        epoch=time.time()
        t=0
        edge=Processor(config,None,clock=lambda:t,wall=lambda:epoch+t,auto_forward=False)
        edge.outbox.enable_occurrence_trace()
        cloud=Admission(cfg0,run,clock=lambda:t,wall=lambda:epoch+t)
        try:
            for i,(t,phase,device,raw,category,identity) in enumerate(data):
                line=raw
                try:
                    item=json.loads(raw)
                    item.pop("timestamp")
                    line=json.dumps(item,sort_keys=True).encode()
                except (UnicodeError,ValueError):
                    pass
                normalized.append([phase,t,device,category,digest(line),len(raw)])
                arrival=Arrival(run,config["gateway"]["id"],uuid4().hex,"node/"+device+"/data",
                                1,False,False,i+1,"a"*32,"b"*32,time.time_ns(),time.monotonic_ns())
                original=encode(arrival,raw)
                frame=utc().encode()+original
                if hasattr(edge,"process"):
                    edge.arrival=arrival
                result=edge.process(arrival.topic,raw,occurrence=arrival.occurrence)
                assert decode(frame[24:],run,arrival.gateway)==(arrival,raw)
                _,other,mid,inserted,repeated=cloud.accept(frame)
                assert not repeated and result==other
                assert (result=="ACCEPTED")==bool(inserted)==(category=="valid"),(cfg["id"],i,category,result)
                if result=="ACCEPTED":
                    row=edge.outbox.head()
                    assert row[3][24:]==frame[24:] and len(row[3])==len(frame)
                    assert row[4]==len(frame)
                    obj=json.loads(raw,parse_float=Decimal)
                    obj.update(gateway_id=arrival.gateway,processed_at=row[3][:24].decode())
                    checked=validate(dumps_forwarded(obj).encode())
                    assert checked['message_id']==identity and checked['timestamp']==obj['timestamp']
                    edge.outbox.acknowledge(row,epoch+t)
                if phase=='offer':
                    issues[result]+=1
        finally:
            edge.close()
    assert issues["ACCEPTED"]=={"clean":120,"noisy":60,"schedule":600}[cfg["scenario"]]
    return dict(digest=sha(json.dumps(normalized).encode()),decisions=dict(issues),
                attempts=len(data),fixture_seed=cfg["seed"])


if __name__=="__main__":
    rows=list(matrix())
    expected={row["id"]:verify(row) for row in rows}
    for a,b in zip(rows[::2],rows[1::2]):
        assert expected[a["id"]]==expected[b["id"]]
    (LAB/"experiment-matrix.json").write_text(json.dumps(rows,indent=2))
    (LAB/"evidence/tests/oracle.json").write_text(json.dumps(expected,indent=2))
    print([(k,v["decisions"]) for k,v in expected.items()])
