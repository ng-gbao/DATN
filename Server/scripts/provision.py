#!/usr/bin/env python3
"""Generate local development secrets. Run once before docker compose up."""

import argparse
import os
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--broker-dns",
        default="mosquitto",
        help="Additional broker DNS SAN; localhost is always included",
    )
    parser.add_argument("--deployment", choices=("standalone", "cohosted"), default="standalone",
                        help="Fresh env template; cohosted preserves mock TLS 8883 and publishes Server on 8884")
    args = parser.parse_args()
    if not args.broker_dns or any(
        c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-"
        for c in args.broker_dns
    ):
        parser.error("broker DNS must be a DNS hostname")
    target = ROOT / "secrets"
    if target.exists() or (ROOT / ".env").exists():
        parser.error(
            "secrets/ or .env already exists; refusing to overwrite credentials"
        )
    target.mkdir(mode=0o700)
    os.umask(0o077)
    run(
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:3072",
        "-nodes",
        "-sha256",
        "-days",
        "365",
        "-subj",
        "/CN=IoT development CA",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-keyout",
        str(target / "ca.key"),
        "-out",
        str(target / "ca.crt"),
    )
    run(
        "openssl",
        "req",
        "-new",
        "-newkey",
        "rsa:3072",
        "-nodes",
        "-subj",
        "/CN=mosquitto",
        "-keyout",
        str(target / "broker.key"),
        "-out",
        str(target / "broker.csr"),
    )
    extensions = target / "broker.ext"
    extensions.write_text(
        f"subjectAltName=DNS:mosquitto,DNS:localhost,DNS:{args.broker_dns},IP:127.0.0.1\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n"
    )
    run(
        "openssl",
        "x509",
        "-req",
        "-in",
        str(target / "broker.csr"),
        "-CA",
        str(target / "ca.crt"),
        "-CAkey",
        str(target / "ca.key"),
        "-CAcreateserial",
        "-days",
        "365",
        "-sha256",
        "-extfile",
        str(extensions),
        "-out",
        str(target / "broker.crt"),
    )
    gateway, consumer = secrets.token_hex(24), secrets.token_hex(24)
    for name, value in {
        "gateway_password": gateway,
        "consumer_password": consumer,
        "influx_password": secrets.token_hex(24),
        "influx_token": secrets.token_hex(32),
        "grafana_password": secrets.token_hex(24),
    }.items():
        (target / name).write_text(value + "\n")
    # Hash stdin data in a throwaway container. No plaintext credentials in argv.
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
        input=f"gateway:{gateway}\nconsumer:{consumer}\n",
        text=True,
        capture_output=True,
        check=True,
    )
    (target / "mqtt_passwords").write_text(hashed.stdout)
    # Compose file secrets are bind mounts: the container users need read access.
    # The parent directory remains 0700, inaccessible to other host users.
    for name in (
        "broker.key",
        "broker.crt",
        "ca.crt",
        "mqtt_passwords",
        "consumer_password",
        "influx_password",
        "influx_token",
        "grafana_password",
    ):
        (target / name).chmod(0o444)
    (ROOT / ".env").write_text((ROOT / (".env.cohosted.example" if args.deployment == "cohosted" else ".env.example")).read_text())
    print(
        "Generated ignored development credentials and certificates in secrets/. Start: docker compose up -d --build"
    )


if __name__ == "__main__":
    main()
