#!/usr/bin/env python3
"""Two-device forwarded telemetry; broker PUBACK is not database confirmation."""

import argparse
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from server.mqtt import TOPIC, client
from server.validation import validate


def telemetry(device, timestamp=None):
    now = (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )
    return {
        "gateway_id": "gw_01",
        "device_id": device,
        "message_id": str(uuid.uuid4()),
        "timestamp": timestamp or now,
        "processed_at": now,
        "measurements": (
            {"temperature_c": 26.4, "humidity_pct": 61.5, "pressure_hpa": 1008.2}
            if device == "node_01"
            else {"aqi": 2, "tvoc_ppb": 150, "eco2_ppm": 500}
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("MQTT_HOST", "localhost"))
    parser.add_argument(
        "--port", type=int, default=int(os.environ.get("MQTT_PORT", "8883"))
    )
    parser.add_argument("--count", type=int, default=1, help="Messages per device")
    parser.add_argument("--same-timestamp", action="store_true")
    args = parser.parse_args()
    ca = os.environ.get("MQTT_CA_FILE", "secrets/ca.crt")
    password = (
        Path(os.environ.get("MQTT_PASSWORD_FILE", "secrets/gateway_password"))
        .read_text()
        .strip()
    )
    connection = client("mock-" + uuid.uuid4().hex, "gateway", password, ca)
    connected = threading.Event()

    def on_connect(c, u, flags, reason, properties):
        if not reason.is_failure:
            connected.set()

    connection.on_connect = on_connect
    connection.connect(args.host, args.port, 30)
    connection.loop_start()
    try:
        if not connected.wait(10):
            raise RuntimeError("broker did not accept connection")
        stamp = telemetry("node_01")["timestamp"] if args.same_timestamp else None
        for _ in range(args.count):
            for device in ("node_01", "node_02"):
                obj = telemetry(device, stamp)
                payload = json.dumps(obj, allow_nan=False).encode()
                validate(payload)
                info = connection.publish(TOPIC, payload, qos=1, retain=False)
                info.wait_for_publish(10)
                if not info.is_published():
                    raise TimeoutError("broker PUBACK timeout")
                print(f"BROKER_PUBACK device={device} message={obj['message_id']}")
    finally:
        connection.disconnect()
        connection.loop_stop()


if __name__ == "__main__":
    main()
