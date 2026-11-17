import argparse
import json
import random
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from gateway.mqtt import Connection

SCENARIOS = ["normal", "malformed", "range", "stale", "future", "sensor", "mismatch", "oversize", "replay"]
def payload(device="node_01", rng=None, scenario="normal"):
    rng = rng or random.Random(0)
    # Seed controls UUID and measurements. Time intentionally remains current.
    data = dict(device_id=device, message_id=str(uuid.UUID(int=rng.getrandbits(128), version=4)),
                timestamp=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                measurements={"temperature_c": round(rng.uniform(20, 30), 2)} if device == "node_01" else {"aqi": rng.randint(1,5), "tvoc_ppb": 140, "eco2_ppm": 710})
    if scenario == "malformed": return b"{"
    if scenario == "oversize": return b"x"*2049
    if scenario == "range": data["measurements"] = {"temperature_c": 999} if device=="node_01" else {"aqi": 99}
    if scenario in ("stale", "future"):
        data["timestamp"] = (datetime.now(timezone.utc)+timedelta(seconds=-121 if scenario=="stale" else 31)).isoformat().replace("+00:00","Z")
    if scenario == "sensor":
        if device != "node_02":
            raise ValueError("The sensor-negative scenario requires node_02's gas-only profile")
        data["measurements"] = {"temperature_c": 25}
    if scenario == "mismatch": data["device_id"] = "node_02" if device=="node_01" else "node_01"
    return json.dumps(data).encode()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--device", choices=["node_01","node_02"], default="node_01")
    p.add_argument("--count", type=int, default=10)
    p.add_argument("--rate", type=float, default=1)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--scenario", choices=SCENARIOS+["mixed","unauthorized"], default="normal")
    a=p.parse_args()
    if a.scenario == "sensor" and a.device != "node_02":
        p.error("--scenario sensor requires --device node_02")
    secrets=json.loads(Path(".local/runtime/credentials.json").read_text())
    c=Connection("127.0.0.1",1883,a.device,secrets[a.device])
    if not c.start(): raise SystemExit("Node connect failed")
    rng=random.Random(a.seed)
    old=None
    try:
        for i in range(a.count):
            scenarios = [s for s in SCENARIOS if s != "sensor" or a.device == "node_02"]
            scenario=rng.choice(scenarios) if a.scenario=="mixed" else a.scenario
            data=old if scenario=="replay" and old else payload(a.device,rng,scenario)
            old=data
            topic=f"node/{a.device}/data" if scenario!="unauthorized" else "node/unknown/data"
            status=c.publish(topic,data)
            print(json.dumps(dict(index=i,scenario=scenario,broker_status=status)),flush=True)
            time.sleep(1/a.rate)
    finally: c.close()
if __name__=="__main__": main()
