"""Generate project-only credentials and CA; never overwrite an existing runtime."""
import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path

root = Path.cwd()
runtime = root / ".local/runtime"
runtime.mkdir(exist_ok=True, mode=0o700)
os.umask(0o077)
if (runtime / "credentials.json").exists():
    raise SystemExit("Runtime already provisioned; preserving credentials")
users = ["node_01", "node_02", "gateway_local", "gateway_server", "receiver"]
credentials = {u: secrets.token_urlsafe(24) for u in users}
(runtime / "credentials.json").write_text(json.dumps(credentials))
env = dict(os.environ, LD_LIBRARY_PATH=str(root / ".tools/mosquitto/usr/lib/x86_64-linux-gnu"))
passwd = shutil.which("mosquitto_passwd") or root / ".tools/mosquitto/usr/bin/mosquitto_passwd"
for name, members in [("local", users[:3]), ("server", users[3:])]:
    # Feed plaintext only through a protected file, then hash in-place.
    p = runtime / (name + ".passwd")
    p.write_text("".join(f"{u}:{credentials[u]}\n" for u in members))
    subprocess.run([str(passwd), "-U", str(p)], env=env, check=True)
def openssl(*args):
    subprocess.run(["openssl", *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for ca in ["mock", "wrong"]:
    openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(runtime/f"{ca}-ca.key"),
            "-out", str(runtime/f"{ca}-ca.crt"), "-days", "365", "-subj", f"/CN=SimuGW {ca} test CA", "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
openssl("req", "-newkey", "rsa:2048", "-nodes", "-keyout", str(runtime/"server.key"),
        "-out", str(runtime/"server.csr"), "-subj", "/CN=localhost")
(runtime/"extensions.cnf").write_text("subjectAltName=DNS:localhost,IP:127.0.0.1\nextendedKeyUsage=serverAuth\n")
openssl("x509", "-req", "-in", str(runtime/"server.csr"), "-CA", str(runtime/"mock-ca.crt"),
        "-CAkey", str(runtime/"mock-ca.key"), "-CAcreateserial", "-out", str(runtime/"server.crt"),
        "-days", "365", "-extfile", str(runtime/"extensions.cnf"))
for name, port in [("local", 1883), ("server", 8883)]:
    lines = [f"listener {port} 127.0.0.1", "allow_anonymous false",
             f"password_file {runtime}/{name}.passwd", f"acl_file {root}/config/{name}.acl",
             "persistence false", "log_dest stdout", "log_type all", "connection_messages true"]
    lines += (root / "config/broker-limits.conf").read_text().splitlines()
    if name == "server":
        lines += [f"certfile {runtime}/server.crt", f"keyfile {runtime}/server.key", "tls_version tlsv1.2"]
    (runtime/f"{name}.conf").write_text("\n".join(lines)+"\n")
(runtime/"gateway.env").write_text("\n".join([
    "GW_LOCAL_MQTT_USERNAME=gateway_local", f"GW_LOCAL_MQTT_PASSWORD={credentials['gateway_local']}",
    "GW_SERVER_MQTT_USERNAME=gateway_server", f"GW_SERVER_MQTT_PASSWORD={credentials['gateway_server']}"])+"\n")
print("Provisioned protected runtime; credentials omitted.")
