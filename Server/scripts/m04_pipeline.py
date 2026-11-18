"""Prepare only synthetic local-broker/Gateway resources inside the verifier copy."""

import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path


def prepare(directory, env, gateway_python, node_port):
    source = Path(__file__).resolve().parents[2] / "Gateway"
    if not gateway_python.is_file():
        raise ValueError(
            "M04 verification requires the separately locked Gateway Python venv"
        )
    private = directory / ".m04"
    private.mkdir(mode=0o700)
    gateway = private / "Gateway"
    (gateway / "config").mkdir(parents=True)
    shutil.copytree(
        source / "src", gateway / "src", ignore=shutil.ignore_patterns("__pycache__")
    )
    for name in ("common.toml", "node_data.schema.json", "local.acl"):
        shutil.copyfile(source / "config" / name, gateway / "config" / name)
    users = {
        user: secrets.token_hex(24) for user in ("node_01", "node_02", "gateway_local")
    }
    raw = "".join(f"{user}:{password}\n" for user, password in users.items())
    hashed = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-i",
            "--entrypoint",
            "sh",
            "eclipse-mosquitto:2.0.22",
            "-c",
            "umask 077; cat > /tmp/passwords; mosquitto_passwd -U /tmp/passwords; cat /tmp/passwords",
        ],
        input=raw,
        text=True,
        capture_output=True,
        check=True,
    )
    (private / "local.passwd").write_text(hashed.stdout)
    (private / "credentials.json").write_text(json.dumps(users))
    (private / "gateway_local_password").write_text(users["gateway_local"])
    shutil.copyfile(source / "config/local.acl", private / "local.acl")
    (private / "local.conf").write_text(
        "\n".join(
            [
                "listener 1883",
                "allow_anonymous false",
                "password_file /m04/local.passwd",
                "acl_file /m04/local.acl",
                "retain_available false",
                "max_qos 1",
                "persistence false",
                "max_packet_size 8192",
                "message_size_limit 4096",
                "memory_limit 33554432",
                "log_dest stdout",
                "log_type all",
            ]
        )
        + "\n"
    )
    if os.getuid() == 0:
        raise ValueError("Run the isolated verifier as a non-root task user")
    override = private / "compose.json"
    override.write_text(
        json.dumps(
            {
                "services": {
                    "node-broker": {
                        "profiles": ["m04"],
                        "image": "eclipse-mosquitto:2.0.22",
                        "user": f"{os.getuid()}:{os.getgid()}",
                        "entrypoint": ["/usr/sbin/mosquitto", "-c", "/m04/local.conf"],
                        "ports": [f"127.0.0.1:{node_port}:1883"],
                        "volumes": [f"{private}:/m04:ro"],
                        "mem_limit": "128m",
                        "cpus": 0.5,
                        "pids_limit": 64,
                        "healthcheck": {
                            "test": [
                                "CMD-SHELL",
                                'mosquitto_sub -h 127.0.0.1 -p 1883 -u gateway_local -P "$(cat /m04/gateway_local_password)" -t node/+/data -q 1 -V mqttv311 -E -W 5',
                            ],
                            "interval": "5s",
                            "timeout": "6s",
                            "retries": 10,
                        },
                    }
                }
            }
        )
    )
    profile = gateway / "config/m04.toml"
    profile.write_text(
        '[gateway]\nid="gw_m04_isolated"\n[local_mqtt]\nport='
        + str(node_port)
        + "\n[server_mqtt]\nport="
        + env["MQTT_PORT"]
        + "\nca_cert_path="
        + json.dumps(str(directory / "secrets/ca.crt"))
        + '\n[logging]\nlog_path=".local/logs/m04.jsonl"\n'
    )
    env["COMPOSE_PROFILES"] = "m04"
    env.update(
        M04_GATEWAY_ROOT=str(gateway),
        M04_GATEWAY_PYTHON=str(gateway_python),
        NODE_MQTT_PORT=str(node_port),
    )
    env["COMPOSE_FILE"] += os.pathsep + str(override)
    # All credentials remain private, local to this newly generated sandbox.
    for path in private.iterdir():
        if path.is_file():
            path.chmod(0o600)
