"""Provision fresh experimental credentials and profiles in a private directory."""
import argparse
import os
import re
import secrets
import shutil
import subprocess as sp
from pathlib import Path
from ipaddress import IPv4Address


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("run")
    parser.add_argument("mode", choices=("m0", "m1"))
    parser.add_argument("address", type=IPv4Address)
    parser.add_argument("--no-trace", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"m10-[a-z0-9-]{1,48}", args.run):
        parser.error("run must start with m10-")
    os.umask(0o077)
    path = args.directory.resolve()
    path.mkdir(mode=0o700)
    broker, influx, consumer, pi = (path/name for name in ("broker", "influx", "consumer", "pi"))
    for sub in (broker, influx, consumer, pi, path/"broker-data"):
        sub.mkdir()
    pw = {role: secrets.token_hex(24) for role in
          ("experiment-gateway", "experiment-consumer", "experiment-pi", "node_01", "node_02", "influx")}
    passwd = shutil.which("mosquitto_passwd")
    if not passwd:
        raise SystemExit("mosquitto_passwd required")
    topic = "experiment/gw_01/raw" if args.mode == "m0" else "gateway/forward"
    def broker_files(directory, port, acl, roles, extra=""):
        passwords = directory/"passwd"
        passwords.write_text("".join(f"{role}:{pw[role]}\n" for role in roles))
        if sp.run([passwd, "-U", str(passwords)], capture_output=True).returncode:
            passwords.unlink()
            raise SystemExit("password file hashing failed")
        (directory/"acl").write_text(acl)
        (directory/"broker.conf").write_text(
            f"{port}\nallow_anonymous false\npassword_file /runtime/passwd\nacl_file /runtime/acl\n"
            "max_queued_messages 10000\nmax_queued_bytes 8388608\nmax_inflight_messages 20\n"
            "max_packet_size 4096\n" + extra)
    broker_files(broker, "listener 8883", f"user experiment-gateway\ntopic write {topic}\n"
                 f"user experiment-consumer\ntopic read {topic}\n", ("experiment-gateway","experiment-consumer"),
                 "certfile /runtime/server.crt\nkeyfile /runtime/server.key\n"
                 "persistence true\npersistence_location /mosquitto/data/\n"
                 "autosave_interval 1\n")
    broker_files(pi, "listener 18885 127.0.0.1", "user experiment-pi\ntopic read node/+/data\n"
                 "user node_01\ntopic write node/node_01/data\nuser node_02\ntopic write node/node_02/data\n",
                 ("experiment-pi","node_01","node_02"))
    def openssl(*command):
        sp.run(["openssl", *command], cwd=broker, check=True, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "7",
            "-subj", "/CN=DATN M10 qualification CA", "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-keyout", "ca.key", "-out", "ca.crt")
    openssl("req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN={args.address}",
            "-keyout", "server.key", "-out", "server.csr")
    (broker/"ext").write_text(f"subjectAltName=IP:{args.address},DNS:broker\nextendedKeyUsage=serverAuth\n")
    openssl("x509", "-req", "-in", "server.csr", "-CA", "ca.crt", "-CAkey", "ca.key",
            "-CAcreateserial", "-days", "7", "-extfile", "ext", "-out", "server.crt")
    (broker/"ca.key").unlink()
    for directory in (consumer, pi):
        shutil.copyfile(broker/"ca.crt", directory/"ca.crt")
    token = secrets.token_hex(32)
    (influx/"influx-password").write_text(pw["influx"])
    (influx/"influx-token").write_text(token)
    (consumer/"influx-token").write_text(token)
    (consumer/"consumer-password").write_text(pw["experiment-consumer"])
    # Consumer UID can read the container mount. Its host parent remains mode 0700.
    for directory in (consumer, influx):
        directory.chmod(0o755)
        for child in directory.iterdir():
            child.chmod(0o644)
    (pi/".m10-experiment").write_text(args.run+"\n")
    (pi/"credentials.env").write_text(
        "GW_LOCAL_MQTT_USERNAME=experiment-pi\nGW_SERVER_MQTT_USERNAME=experiment-gateway\n"
        f"GW_LOCAL_MQTT_PASSWORD={pw['experiment-pi']}\nGW_SERVER_MQTT_PASSWORD={pw['experiment-gateway']}\n"
        f"M10_NODE_01_PASSWORD={pw['node_01']}\nM10_NODE_02_PASSWORD={pw['node_02']}\n")
    (pi/"runtime.toml").write_text(
        f'[local_mqtt]\nport=18885\n[server_mqtt]\nhost="{args.address}"\nport=18887\ntopic="{topic}"\n'
        'ca_cert_path="ca.crt"\n[replay]\nsqlite_path="gateway.sqlite3"\n[logging]\nlog_path="gateway.jsonl"\n')
    (path/"compose.env").write_text(
        f"M10_UID={os.getuid()}\nM10_GID={os.getgid()}\nM10_BIND={args.address}\nM10_RUNTIME={path}\n"
        f"M10_RUN={args.run}\nM10_MODE={args.mode}\nM10_TRACE={int(not args.no_trace)}\n")


if __name__ == "__main__":
    main()
