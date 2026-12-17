"""Deterministic, bounded ESP32-compatible publisher for the isolated listener."""
import argparse
from datetime import datetime, timezone
import json
import os
import random
import time
from uuid import UUID

import paho.mqtt.client as mqtt
from gateway.trace import Trace, digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run")
    parser.add_argument("--seed", type=int, default=500)
    parser.add_argument("--trace", action="store_true")
    args = parser.parse_args()
    trace = Trace(f"publisher-{args.seed}.jsonl", args.run, "publisher") if args.trace else None
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"{args.run}-pub-{args.seed}")
    client.username_pw_set("node_01", os.environ["M10_NODE_01_PASSWORD"])
    client.connect("127.0.0.1", 18885)
    client.loop_start()
    rng = random.Random(args.seed)
    topic = "node/node_01/data"
    try:
        for index, case in enumerate(("valid", "malformed", "valid", "range", "valid", "replay", "valid")):
            identity = str(UUID(int=rng.getrandbits(128), version=4))
            timestamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
            obj = dict(device_id="node_01", message_id=identity, timestamp=timestamp,
                       measurements=dict(temperature_c=18.5+index, aqi=2))
            if case=="malformed":
                payload, identity = b"\xff{", None
            elif case=="replay":
                payload, identity = previous, previous_id
            else:
                if case=="range":
                    obj["measurements"]["temperature_c"] = 1000
                payload = json.dumps(obj, separators=(",", ":")).encode()
                if case=="valid":
                    previous, previous_id = payload, identity
            data = dict(publisher_attempt_id=f"{args.seed}-{index}", topic=topic, qos=1, retain=False,
                        raw_digest=digest(payload), application_id=identity, bytes=len(payload), case=case)
            if trace:
                trace("publisher_attempt", **data)
            info = client.publish(topic, payload, qos=1)
            if trace:
                trace("publisher_return", rc=int(info.rc), mid=info.mid, **data)
            info.wait_for_publish(5)
            if not info.is_published():
                raise RuntimeError("publisher did not receive PUBACK")
            if trace:
                trace("publisher_puback", mid=info.mid, **data)
            print(json.dumps(dict(**data, timestamp=None if case=="malformed" else
                                  json.loads(payload)["timestamp"], payload_hex=payload.hex())), flush=True)
            time.sleep(.25)
    finally:
        client.disconnect()
        client.loop_stop()
        if trace:
            trace.close()


if __name__ == "__main__":
    main()
