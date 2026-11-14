"""Bounded mock load; measures confirmed storage, not broker PUBACK throughput."""

import argparse
import csv
import io
import json
import os
import platform
import subprocess
import threading
import time
import uuid
from pathlib import Path

from scripts.mock_gateway import telemetry
from server.mqtt import TOPIC, client

ROOT = Path(__file__).resolve().parents[1]


def compose(*args):
    return subprocess.run(
        ["docker", "compose", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    ).stdout


def run_load(messages=200):
    connection = client(
        "load-" + uuid.uuid4().hex,
        "gateway",
        (ROOT / "secrets/gateway_password").read_text().strip(),
        str(ROOT / "secrets/ca.crt"),
    )
    connected = threading.Event()
    connection.on_connect = (
        lambda c, u, f, r, p: connected.set() if not r.is_failure else None
    )
    connection.connect("127.0.0.1", int(os.environ.get("MQTT_PORT", "8883")), 30)
    connection.loop_start()
    try:
        if not connected.wait(10):
            raise TimeoutError("broker authentication timeout")
        stamp = telemetry("node_01")["timestamp"]
        objects = [
            telemetry("node_01" if i % 2 == 0 else "node_02", stamp)
            for i in range(messages)
        ]
        duplicates = objects[::10]
        rejected_before = compose("logs", "--no-color", "consumer").count("REJECTED:")
        started = time.monotonic()

        def publish(value):
            info = connection.publish(TOPIC, value, qos=1, retain=False)
            info.wait_for_publish(10)
            if not info.is_published():
                raise TimeoutError("broker PUBACK timeout")

        for obj in objects:
            publish(json.dumps(obj))
        for obj in duplicates:
            publish(json.dumps({**obj, "message_id": obj["message_id"].upper()}))
            publish('{"invalid":true}')
        publish_seconds = time.monotonic() - started
        ids = [obj["message_id"] for obj in objects]
        sql = "import sqlite3,json,sys; c=sqlite3.connect('/state/inbox.sqlite3'); ids=json.loads(sys.argv[1]); marks=','.join('?' for _ in ids); print(json.dumps(dict(c.execute('SELECT delivered,count(*) FROM inbox WHERE message IN ('+marks+') GROUP BY delivered',ids))))"
        deadline = time.monotonic() + 90
        while True:
            counts = json.loads(
                compose("exec", "-T", "consumer", "python", "-c", sql, json.dumps(ids))
            )
            if counts == {"1": messages}:
                break
            if time.monotonic() >= deadline:
                raise AssertionError(
                    f"storage did not drain within 90 seconds: {counts}"
                )
            time.sleep(0.2)
        confirmed_seconds = time.monotonic() - started
        flux = f'from(bucket: {json.dumps(os.environ.get("INFLUX_BUCKET", "telemetry"))}) |> range(start: -10m) |> filter(fn:(r)=> r._measurement == "telemetry" and r._field == "source_message_id") |> filter(fn:(r)=> contains(value:r.message_id, set:{json.dumps(ids)})) |> group() |> count()'
        raw = compose(
            "exec",
            "-T",
            "influxdb",
            "sh",
            "-c",
            'exec influx query --raw --org "$DOCKER_INFLUXDB_INIT_ORG" --token "$(cat /run/secrets/influx_token)" "$1"',
            "sh",
            flux,
        )
        rows = [
            r for r in csv.reader(io.StringIO(raw)) if r and not r[0].startswith("#")
        ]
        assert int(rows[-1][-1]) == messages, (
            "actual Influx point count differs from durable delivery count"
        )
        rejected = (
            compose("logs", "--no-color", "consumer").count("REJECTED:")
            - rejected_before
        )
        assert rejected == len(duplicates), (rejected, len(duplicates))
        health = compose("ps", "--format", "{{.Health}}", "consumer").strip()
        assert health == "healthy", health
        return {
            "unique_messages": messages,
            "devices": 2,
            "duplicate_deliveries": len(duplicates),
            "invalid_messages": len(duplicates),
            "observed_rejections": rejected,
            "stored_influx_points": messages,
            "pending_workload_messages": 0,
            "consumer_health": health,
            "publish_seconds": round(publish_seconds, 3),
            "confirmed_storage_seconds": round(confirmed_seconds, 3),
            "confirmed_unique_messages_per_second": round(
                messages / confirmed_seconds, 2
            ),
            "architecture": platform.machine(),
            "host_visible_cpus": os.cpu_count(),
            "docker_version": subprocess.check_output(
                ["docker", "version", "--format", "{{.Server.Version}}"], text=True
            ).strip(),
            "limits": "consumer 1 CPU/256MiB; Influx 2 CPUs/1GiB; Grafana 1 CPU/512MiB",
            "limitations": "Single publisher, bounded synthetic burst, all source timestamps identical; timings include host CLI/polling overhead. Not a sustained capacity benchmark or physical Gateway latency measurement.",
        }
    finally:
        connection.disconnect()
        connection.loop_stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--messages", type=int, default=200)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 2 <= args.messages <= 2000:
        parser.error("messages must be 2 through 2000")
    report = json.dumps(run_load(args.messages), indent=2) + "\n"
    print(report, end="")
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report)


if __name__ == "__main__":
    main()
