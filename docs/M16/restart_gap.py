"""Reconcile broker-confirmed inputs that fell inside the isolated subscriber gap."""
from collections import Counter
from datetime import datetime
import json


def identify(path, publisher):
    journal=path/"pi-journal.txt"
    if not journal.is_file():
        return None
    phases={x["event"]:x["utc_ns"] for x in map(json.loads,(path/"phases.jsonl").read_text().splitlines())}
    if "restart_stop" not in phases or "outage_end" not in phases:
        return None
    events=[]
    for line in journal.read_text().splitlines():
        if not line.startswith("{"):
            continue
        row=json.loads(line)
        if row.get("host")=="127.0.0.1" and row.get("port")==18885:
            events.append(row)
    for index,prior in enumerate(events):
        if prior.get("outcome")!="disconnected":
            continue
        found=next((e for e in events[index+1:] if e.get("outcome")=="subscribed"),None)
        if found:
            bound=lambda e: round(datetime.fromisoformat(e["timestamp"]).timestamp()*1e9)
            start,end=bound(prior),bound(found)
            if not phases["restart_stop"]-250_000_000<=start<end<=phases["outage_end"]+250_000_000:
                continue
            acks={e.get("source_id"):e for e in publisher if e["event"]=="source_puback"}
            losses=[e for e in publisher if e["event"]=="source_attempt" and e["source_id"] in acks
                    and start+1_000_000<acks[e["source_id"]]["utc_ns"]<end-1_000_000]
            return dict(start_ns=start,end_ns=end,occurrences=[e["source_id"] for e in losses],
                        digests=dict(Counter(e["raw_digest"] for e in losses)),
                        structurally_valid=sum(e["category"]=="valid" for e in losses))
    return None
