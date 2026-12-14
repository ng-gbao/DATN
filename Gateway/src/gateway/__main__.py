import argparse
import json
import os
import queue
import signal
import time
import sqlite3
from pathlib import Path
from .config import load
from .mqtt import Forwarder, configured
from .processing import Processor, utc
from .ingress import Ingress

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config/vm.toml")
    args = parser.parse_args()
    config = load(args.config)
    messages = Ingress(config["validation"]["max_payload_bytes"],
                       config["ingress"]["max_queue_bytes"], config["ingress"]["max_queue_messages"])
    stop = False
    def shutdown(*args):
        nonlocal stop
        stop = True
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    forward = Forwarder(config["server_mqtt"])
    processor = Processor(config, forward, auto_forward=False)
    def enqueue(message):
        messages.put(message)
    local = configured(config["local_mqtt"], on_message=enqueue, topic=config["local_mqtt"]["topic"])
    local.start(timeout=1)
    last_health = None
    started = False
    last_snapshot = None
    last_summary = 0.0
    try:
        while not stop:
            if processor.adaptive is not None:
                processor.sample_ingress(messages.occupancy)
            try:
                topic, payload, qos, retain = messages.get(timeout=processor.wait_timeout(config["outbox"]["poll_interval_seconds"]))
            except queue.Empty:
                pass
            else:
                processor.process(topic, payload, qos, retain)
            for reason, count in messages.rejected().items():
                processor.reject_ingress(reason, count)
            processor.drain()
            processor.log.flush_pending()
            health = dict(status="ready" if local.ready.is_set() and forward.connection.ready.is_set() else "degraded",
                          local=local.status(), server=forward.connection.status())
            health_changed = health != last_health
            if health_changed:
                print(json.dumps(dict(timestamp=utc(), outcome=health["status"], health=health)), flush=True)
                if health["status"] == "ready" and not started:
                    print(json.dumps(dict(timestamp=utc(), outcome="started")), flush=True)
                    started = True
                last_health = health
            snapshot = dict(processor.summary(include_adaptive_timing=False), health=health,
                            ingress=messages.summary(), process_id=os.getpid())
            if snapshot != last_snapshot and (health_changed or time.monotonic() - last_summary >= 1):
                path = Path(config["logging"]["log_path"]).with_suffix(".summary.json")
                temp = path.with_suffix(".tmp")
                published = snapshot
                if processor.adaptive is not None:
                    published = dict(snapshot, adaptive=processor.adaptive.summary())
                temp.write_text(json.dumps(published, indent=2))
                temp.replace(path)
                last_snapshot = snapshot
                last_summary = time.monotonic()
                used = sum(p.stat().st_size for pattern in (
                    str(Path(config["logging"]["log_path"])) + "*",
                    str(Path(config["replay"]["sqlite_path"])) + "*")
                    for p in Path(pattern).parent.glob(Path(pattern).name) if p.is_file())
                if used > config["storage"]["budget_bytes"]:
                    raise OSError("Application storage budget exceeded")
    except (OSError, sqlite3.Error) as error:
        print(json.dumps(dict(timestamp=utc(), outcome="degraded", reason_code="STORAGE_ERROR",
                              error_type=type(error).__name__)), flush=True)
        raise
    finally:
        local.close()
        forward.close()
        processor.close()

if __name__ == "__main__":
    main()
