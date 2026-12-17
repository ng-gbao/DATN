"""Deterministic static output comparing two Gateway source trees."""
import argparse
from datetime import datetime
from pathlib import Path
import json
import os
import tempfile
import tomllib

from gateway.processing import Processor


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("gateway",type=Path)
    parser.add_argument("fixtures",type=Path)
    args=parser.parse_args()
    os.chdir(args.gateway)
    catalog=json.loads((args.fixtures/"index.json").read_text())
    wall=datetime.fromisoformat(catalog["clock"]).timestamp()
    cfg=tomllib.loads(Path("config/common.toml").read_text())
    with tempfile.TemporaryDirectory(prefix="datn-m10-parity-") as temp:
        cfg["logging"]["log_path"]=temp+"/gateway.jsonl"
        cfg["replay"]["sqlite_path"]=temp+"/replay.sqlite3"
        decisions=[]
        mono=0
        worker=Processor(cfg,None,clock=lambda:mono,wall=lambda:wall,auto_forward=False)
        try:
            for case in catalog["fixtures"]:
                if case["envelope"]!="source":
                    continue
                mono+=1
                reason=worker.process(case["topic"],(args.fixtures/case["path"]).read_bytes(),case["qos"],case["retain"])
                row=worker.outbox.head()
                projected=None
                if row:
                    projected=json.loads(row[3])
                    del projected["processed_at"]
                    worker.outbox.acknowledge(row,wall)
                decisions.append(dict(case=case["path"],reason=reason,output=projected))
            for _ in range(12):
                decisions.append(worker.process("node/node_01/data",b"{"))
        finally:
            worker.close()
    print(json.dumps(decisions,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
