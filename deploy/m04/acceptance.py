"""Repeatable M05 read-only acceptance. No publishing, installation or service changes."""

import argparse
import base64
import csv
from datetime import datetime, timezone
import io
import ipaddress
import json
import os
import re
import socket
import ssl
import subprocess
import time
import tomllib
import uuid
from pathlib import Path
from urllib.request import Request, urlopen

from .validate import result


class Unverified(Exception):
    pass


def run(command, cwd=None):
    process = subprocess.run(
        command, cwd=cwd, capture_output=True, text=True, timeout=15
    )
    if process.returncode:
        if (
            "permission denied" in process.stderr.lower()
            or "access denied" in process.stderr.lower()
        ):
            raise Unverified("Permission denied; use the reviewed service account.")
        raise ValueError("Read-only command failed; inspect the service locally.")
    if len(process.stdout) > 2_000_000:
        raise ValueError("Unexpectedly large response; narrow the query.")
    return process.stdout


def secret(path):
    path = Path(path).resolve()
    stat = path.stat()
    # Compose file secrets are read-only0444 for container UIDs, protected by a
    # task/operator-owned0700 host directory. Do not chmod or duplicate them.
    protected_parent = any(
        p.stat().st_uid == os.getuid() and not p.stat().st_mode & 0o077
        for p in path.parents
    )
    if stat.st_mode & 0o022 or (stat.st_mode & 0o077 and not protected_parent):
        raise ValueError(
            "Credential file needs private permissions or a private owning directory."
        )
    value = path.read_text().strip()
    if not value:
        raise ValueError("Credential file is empty.")
    return value


def http(url, username=None, password_file=None, data=None):
    headers = {"Content-Type": "application/json"}
    if username and password_file:
        headers["Authorization"] = (
            "Basic "
            + base64.b64encode(
                (username + ":" + secret(password_file)).encode()
            ).decode()
        )
    request = Request(
        url, headers=headers, data=None if data is None else json.dumps(data).encode()
    )
    with urlopen(request, timeout=10) as response:
        return json.loads(response.read(2_000_001))


def mqtt_probe(settings):
    """MQTT3.1.1 CONNECT/CONNACK only. A successful login is not message storage."""

    def text(value):
        raw = value.encode()
        return len(raw).to_bytes(2, "big") + raw

    payload = text("m05-inspect-" + uuid.uuid4().hex)
    flags = 2
    if settings.get("username") and settings.get("password_file"):
        flags |= 0xC0
        payload += text(settings["username"]) + text(secret(settings["password_file"]))
    else:
        raise Unverified(
            "Configure the existing account and protected password file to verify authentication."
        )
    packet = b"\x00\x04MQTT\x04" + bytes([flags]) + b"\x00\x0a" + payload
    remaining = len(packet)
    length = bytearray()
    while True:
        byte = remaining % 128
        remaining //= 128
        length.append(byte | (128 if remaining else 0))
        if not remaining:
            break
    with socket.create_connection(
        (settings["host"], settings["port"]), timeout=8
    ) as raw:
        connection = raw
        if settings.get("tls", True):
            context = ssl.create_default_context(cafile=settings["ca_file"])
            connection = context.wrap_socket(
                raw, server_hostname=settings.get("server_name", settings["host"])
            )
        with connection:
            connection.settimeout(8)
            connection.sendall(b"\x10" + length + packet)
            answer = b""
            while len(answer) < 4:
                part = connection.recv(4 - len(answer))
                if not part:
                    break
                answer += part
            if answer != b"\x20\x02\x00\x00":
                raise ValueError(
                    "MQTT authentication refused or malformed CONNACK; check the existing account."
                )
            connection.sendall(b"\xe0\x00")
    return "Verified MQTT3.1.1 authentication" + (
        " and certificate chain/hostname."
        if settings.get("tls", True)
        else " on local plaintext broker."
    )


def tls_probe(settings):
    context = ssl.create_default_context(cafile=settings["ca_file"])
    with socket.create_connection(
        (settings["host"], settings["port"]), timeout=8
    ) as raw:
        with context.wrap_socket(
            raw, server_hostname=settings.get("server_name", settings["host"])
        ):
            pass
    return "Certificate chain, hostname and TLS handshake verified; this does not prove MQTT login."


def compose(settings, *args):
    project = settings["project"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project):
        raise ValueError("Invalid explicit Compose project.")
    return run(["docker", "compose", "-p", project, *args], cwd=settings["directory"])


def require(condition, detail):
    if not condition:
        raise ValueError(detail)
    return detail


def csv_rows(raw):
    header = None
    types = None
    rows = []
    for row in csv.reader(io.StringIO(raw)):
        if row and row[0] == "#datatype":
            types = row
        if not row or row[0].startswith("#"):
            continue
        if "_field" in row:
            header = row
        elif header:
            if len(row) != len(header) or types is None:
                raise ValueError("Malformed annotated Influx CSV.")
            value = dict(zip(header, row))
            value["_type"] = types[header.index("_value")]
            rows.append(value)
    return rows


def checks(config, groups, device=None, message_id=None, timestamp=None):
    output = []

    def probe(name, action):
        try:
            detail = action()
            output.append(result(name, "PASS", detail))
        except (Unverified, KeyError, FileNotFoundError) as error:
            detail = (
                str(error)
                if isinstance(error, Unverified)
                else "Required configuration, observation or CLI is unavailable; inspect locally."
            )
            output.append(result(name, "UNVERIFIED", detail))
        except PermissionError:
            output.append(
                result(
                    name,
                    "UNVERIFIED",
                    "Permission denied; use the reviewed service account.",
                )
            )
        except (
            OSError,
            ValueError,
            TypeError,
            IndexError,
            AttributeError,
            subprocess.SubprocessError,
        ):
            output.append(
                result(
                    name,
                    "FAIL",
                    "Probe failed, malformed response, or requirement not met; inspect locally. No credentials are included.",
                )
            )

    server = config.get("server", {})
    gateway = config.get("gateway", {})
    node = config.get("node", {})
    if "server" in groups:
        probe("server.tls", lambda: tls_probe(server["mqtt"]))
        probe("server.mqtt_auth", lambda: mqtt_probe(server["mqtt"]))

        def configuration():
            model = json.loads(compose(server, "config", "--format", "json"))
            ports = model["services"]["mosquitto"]["ports"]
            require(
                any(
                    int(p["target"]) == 8883
                    and int(p["published"]) == server.get("expected_host_port", 8884)
                    for p in ports
                ),
                "Expected host port must map to TLS8883.",
            )
            require(
                not model["services"]["influxdb"].get("ports"),
                "Influx administration must remain internal.",
            )
            return "Compose port mapping and internal Influx administration verified from configuration."

        probe("server.compose", configuration)
        probe(
            "server.influx",
            lambda: require(
                "OK" in compose(server, "exec", "-T", "influxdb", "influx", "ping"),
                "Influx ping must return OK.",
            ),
        )
        probe(
            "server.consumer",
            lambda: (
                compose(
                    server, "exec", "-T", "consumer", "python", "-m", "server.health"
                )
                and "Consumer readiness verified."
            )
            or "Consumer readiness verified.",
        )
        probe(
            "server.grafana",
            lambda: require(
                http(server["grafana_url"] + "/api/health")["database"] == "ok",
                "Grafana database must be healthy.",
            ),
        )
        probe(
            "server.dashboard",
            lambda: require(
                bool(
                    http(
                        server["grafana_url"] + "/api/dashboards/uid/m04-telemetry",
                        server["grafana_username"],
                        server["grafana_password_file"],
                    )["dashboard"]["panels"]
                ),
                "M04 dashboard must be provisioned.",
            ),
        )
    if "gateway" in groups:
        probe(
            "gateway.sta",
            lambda: require(
                "Connected to " in run(["iw", "dev", "wlan0", "link"]),
                "STA must remain associated.",
            ),
        )

        def ap():
            info = run(["iw", "dev", "wlan1", "info"])
            addresses = json.loads(run(["ip", "-j", "address", "show", "dev", "wlan1"]))
            require("type AP" in info, "wlan1 must be AP.")
            require(
                any(
                    a.get("local") == "192.168.50.1" and a.get("prefixlen") == 24
                    for i in addresses
                    for a in i["addr_info"]
                ),
                "AP subnet must match.",
            )
            return "AP interface type and192.168.50.1/24 observed; radio performance is not certified."

        probe("gateway.ap", ap)

        def channel():
            sta = run(["iw", "dev", "wlan0", "info"])
            apinfo = run(["iw", "dev", "wlan1", "info"])

            def identity(info):
                return (
                    re.search(r"wiphy (\d+)", info)[1],
                    re.search(r"channel (\d+)", info)[1],
                )

            return require(
                identity(sta) == identity(apinfo),
                "Observed STA/AP phy and channel must match; regulatory and phy combination review remains required.",
            )

        probe("gateway.channel", channel)

        def ownership():
            sta = run(["nmcli", "-g", "GENERAL.STATE", "device", "show", "wlan0"])
            apstate = run(["nmcli", "-g", "GENERAL.STATE", "device", "show", "wlan1"])
            return require(
                sta.strip().startswith("100 ") and apstate.strip() == "10 (unmanaged)",
                "NetworkManager owns connected wlan0 and leaves wlan1 unmanaged.",
            )

        probe("gateway.ownership", ownership)
        for service in (
            "datn-node-ap",
            "datn-node-guard",
            "datn-hostapd",
            "datn-dhcp",
            "datn-local-broker",
            "simugw-m04",
        ):
            probe(
                "gateway.service." + service,
                lambda s=service: require(
                    run(["systemctl", "is-active", s + ".service"]).strip() == "active",
                    "Required service must be active.",
                ),
            )
            probe(
                "gateway.enabled." + service,
                lambda s=service: require(
                    run(["systemctl", "is-enabled", s + ".service"]).strip()
                    == "enabled",
                    "Required service must be enabled; real reboot qualification remains pending.",
                ),
            )

        def listener():
            addresses = set()
            for line in run(["ss", "-H", "-lnt"]).splitlines():
                parts = line.split()
                if len(parts) >= 4 and parts[3].endswith(":1883"):
                    addresses.add(parts[3].rsplit(":", 1)[0])
            return require(
                addresses == {"127.0.0.1", "192.168.50.1"},
                "Local1883 listeners must be confined to loopback and AP.",
            )

        probe("gateway.mqtt_exposure", listener)

        def dhcp():
            listeners = run(["ss", "-H", "-lun"])
            require(
                any(
                    re.search(r":67\s", line)
                    and ("192.168.50.1" in line or "%wlan1" in line)
                    for line in listeners.splitlines()
                ),
                "Verify the AP DHCP listener with ss and dnsmasq logs.",
            )
            return "AP DHCP listener observed; a real DHCP lease exchange remains a separate hardware test."

        probe("gateway.dhcp_listener", dhcp)

        def synchronized():
            tracking = run(["chronyc", "tracking"])
            sources = run(["chronyc", "sources"])
            require(
                bool(re.search(r"Leap status\s*:\s*Normal", tracking))
                and bool(re.search(r"^[\^=#]\*", sources, re.M)),
                "Chrony must have normal leap status and selected trusted source.",
            )
            return "Chrony synchronization observed; verify Node receives Pi time separately."

        probe("gateway.ntp", synchronized)
        probe("gateway.local_mqtt", lambda: mqtt_probe(gateway["mqtt"]))
        probe("gateway.upstream_tls", lambda: tls_probe(server["mqtt"]))
        probe(
            "gateway.python",
            lambda: require(
                run(
                    [
                        gateway["python"],
                        "-c",
                        "import sys,paho.mqtt; assert sys.version_info[:2]==(3,13)",
                    ]
                ).strip()
                == "",
                "Python3.13 and Paho import verified.",
            ),
        )

        def summary():
            path = Path(gateway["summary_file"])
            if time.time() - path.stat().st_mtime > 30:
                raise ValueError("Gateway summary is stale.")
            value = json.loads(path.read_text())
            return require(
                value["health"]["status"] == "ready"
                and value["health"]["local"]["subscribed"] is True,
                "Gateway SUBACK and upstream connection readiness required.",
            )

        probe("gateway.readiness", summary)
    if "node" in groups:
        stats = {}

        def node_stats():
            stats.update(http(node["url"] + "/stats"))
            return require(
                stats["chip_model"] == "ESP32-C3", "ESP32-C3 diagnostics observed."
            )

        probe("node.http", node_stats)
        probe(
            "node.address",
            lambda: require(
                ipaddress.ip_address(stats["local_ip"])
                in ipaddress.ip_network("192.168.50.0/24"),
                "Node address must belong to the AP subnet. DHCP assignment needs lease evidence.",
            ),
        )

        def lease():
            address = str(ipaddress.ip_address(stats["local_ip"]))
            return require(
                any(
                    len(row.split()) >= 3 and row.split()[2] == address
                    for row in Path(gateway["leases_file"]).read_text().splitlines()
                ),
                "Node address must appear in DHCP lease evidence.",
            )

        probe("node.dhcp_lease", lease)
        probe(
            "node.firmware",
            lambda: require(
                stats["firmware"] == node["expected_version"],
                "Firmware reported version must match the release inventory.",
            ),
        )

        def sensors():
            values = stats["sensors"]
            return require(
                all(
                    type(values[s]["available"]) is bool and values[s]["available"]
                    for s in node.get("required_sensors", ["bme280", "aht2x", "ens160"])
                ),
                "All operator-required sensors must be available; validate physical readings separately.",
            )

        probe("node.sensors", sensors)
        probe(
            "node.peripheral_power",
            lambda: require(
                stats["power"]["available"] is True
                and stats["power"]["out_of_range"] is False,
                "INA219 peripheral rail must be available and in range; calibrate physically.",
            ),
        )
        for feature in ("mqtt_connected", "time_synchronized", "mqtt_publish_success"):
            probe(
                "node." + feature,
                lambda f=feature: require(
                    stats[f] is True, "Explicit runtime diagnostic must be true."
                ),
            )
        output.append(
            result(
                "node.binary_identity",
                "UNVERIFIED",
                "/stats exposes a version, not a binary/source digest; retain the private build manifest and flashing receipt.",
            )
        )
    if "e2e" in groups:
        if not device or not message_id or not timestamp:
            output.append(
                result(
                    "e2e.identity",
                    "UNVERIFIED",
                    "Supply a real observed --device, --message-id and --timestamp; no synthetic message is sent.",
                )
            )
            return output
        if (
            device not in ("node_01", "node_02")
            or str(uuid.UUID(message_id)).lower() != message_id.lower()
            or uuid.UUID(message_id).version != 4
        ):
            raise ValueError("Use a registered identity and observed UUIDv4.")
        expected = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if expected.tzinfo is None or expected.utcoffset().total_seconds() != 0:
            raise ValueError("Expected timestamp must be UTC.")

        def gateway_acceptance():
            # Read a bounded tail only; never emit raw log content.
            with Path(gateway["events_file"]).open("rb") as stream:
                stream.seek(0, 2)
                stream.seek(max(0, stream.tell() - 2_000_000))
                raw = stream.read().decode("utf-8")
            events = []
            for line in raw.splitlines():
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
            own = [
                e
                for e in events
                if e.get("device_id") == device
                and str(e.get("message_id", "")).lower() == message_id.lower()
            ]
            return require(
                any(e.get("reason_code") == "ACCEPTED" for e in own),
                "Matching Gateway durable-acceptance event required.",
            )

        probe("e2e.gateway_acceptance", gateway_acceptance)

        def forwarded():
            events = [
                json.loads(line)
                for line in Path(gateway["events_file"]).read_text().splitlines()
            ]
            return require(
                any(
                    e.get("device_id") == device
                    and str(e.get("message_id", "")).lower() == message_id.lower()
                    and e.get("reason_code") == "FORWARDED_CONFIRMED"
                    for e in events
                ),
                "Matching Gateway upstream PUBACK event required; this alone is not storage.",
            )

        probe("e2e.forwarding", forwarded)

        def influx():
            bucket = server["bucket"]
            flux = (
                "from(bucket: "
                + json.dumps(bucket)
                + ') |> range(start: 0) |> filter(fn: (r) => r._measurement == "telemetry" and r.device_id == '
                + json.dumps(device)
                + " and r.message_id == "
                + json.dumps(message_id.lower())
                + ")"
            )
            raw = compose(
                server,
                "exec",
                "-T",
                "influxdb",
                "sh",
                "-c",
                'exec influx query --raw --org "$DOCKER_INFLUXDB_INIT_ORG" --token "$(cat /run/secrets/influx_token)" "$1"',
                "sh",
                flux,
            )
            rows = csv_rows(raw)
            require(bool(rows), "Matching point must exist.")
            registry = json.loads(
                (
                    Path(__file__).resolve().parents[2]
                    / "docs/contracts/m04/measurements.json"
                ).read_text()
            )
            types = {f["name"]: f["influx_type"] for f in registry["measurements"]}
            numeric = [r for r in rows if r["_field"] in types]
            require(bool(numeric), "Numeric measurement required.")
            require(
                all(
                    r["device_id"] == device
                    and datetime.fromisoformat(r["_time"].replace("Z", "+00:00"))
                    == expected
                    for r in rows
                ),
                "Stored identity/event time must match.",
            )
            require(
                all(
                    r["_type"]
                    == ("long" if types[r["_field"]] == "integer" else "double")
                    for r in numeric
                ),
                "Registry numeric storage types must match.",
            )
            return "Matching Influx point, event timestamp and numeric field types verified; storage is confirmed independently of PUBACK."

        probe("e2e.influx_storage", influx)

        def grafana_query():
            data = {
                "queries": [
                    {
                        "refId": "A",
                        "datasource": {"type": "influxdb", "uid": "thesis-influx"},
                        "query": "from(bucket: "
                        + json.dumps(server["bucket"])
                        + ") |> range(start: 0) |> filter(fn: (r) => r.device_id == "
                        + json.dumps(device)
                        + " and r.message_id == "
                        + json.dumps(message_id.lower())
                        + ")",
                    }
                ],
                "from": "0",
                "to": str(int(time.time() * 1000)),
            }
            value = http(
                server["grafana_url"] + "/api/ds/query",
                server["grafana_username"],
                server["grafana_password_file"],
                data,
            )["results"]["A"]
            return require(
                not value.get("error")
                and any(
                    v
                    for f in value.get("frames", [])
                    for v in f.get("data", {}).get("values", [])
                ),
                "Grafana query must succeed with matching data.",
            )

        probe("e2e.grafana_query", grafana_query)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--group",
        choices=["server", "gateway", "node", "e2e"],
        action="append",
        required=True,
    )
    parser.add_argument("--device")
    parser.add_argument("--message-id")
    parser.add_argument("--timestamp")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Sanitized JSON to stdout; contains no addresses, credentials or raw service output",
    )
    args = parser.parse_args()
    try:
        with args.config.open("rb") as stream:
            config = tomllib.load(stream)
        values = checks(
            config, args.group, args.device, args.message_id, args.timestamp
        )
    except (OSError, ValueError):
        values = [
            result(
                "configuration",
                "FAIL",
                "Cannot parse private acceptance configuration or identity; inspect locally.",
            )
        ]
    if args.json:
        print(json.dumps({"mode": "READ_ONLY", "checks": values}, indent=2))
    else:
        for value in values:
            print(f"{value['status']:14} {value['check']}: {value['detail']}")
    raise SystemExit(
        1
        if any(v["status"] == "FAIL" for v in values)
        else 2
        if any(v["status"] == "UNVERIFIED" for v in values)
        else 0
    )


if __name__ == "__main__":
    main()
