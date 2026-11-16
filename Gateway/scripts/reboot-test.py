#!/usr/bin/env python3
"""Observe installed services; never enable linger or reboot.

Run with .venv/bin/python. Evidence is private and confined to .local/reports/.
Only regression mode invokes test.sh, which stops and restores project services.
"""
import argparse
import contextlib
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import random
import re
import shutil
import sqlite3
import ssl
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
os.umask(0o077)
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
sys.pycache_prefix = str(ROOT / ".local/cache/python")
from gateway.config import load
from gateway.mqtt import Connection
from scripts.node import payload

SERVICES = [f"simugw-{s}.service" for s in ("local", "server", "processing")]
BASE = ROOT / ".local/reports/reboot-test"


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def command(folder, name, args):
    result = subprocess.run(args, text=True, capture_output=True, timeout=40)
    (folder / name).write_text("$ " + " ".join(args) + "\n" + result.stdout + result.stderr)
    return result


def properties(args):
    result = subprocess.run(args, text=True, capture_output=True, timeout=15)
    if result.returncode:
        raise RuntimeError("Unable to inspect systemd/login state: " + result.stderr)
    return dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)


def rows(path):
    # mode=rw refuses to create a missing DB; no replay claims or cleanup here.
    with contextlib.closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)) as db:
        integrity = db.execute("PRAGMA integrity_check").fetchall()
        data = db.execute("SELECT device,id,expires FROM replay ORDER BY device,id").fetchall()
    if integrity != [("ok",)]:
        raise RuntimeError("Replay database integrity check failed")
    return data


def snapshot(folder, config):
    data = rows(Path(config["replay"]["sqlite_path"]))
    save(folder / "replay-rows.json", data)
    with contextlib.closing(sqlite3.connect(Path(config["replay"]["sqlite_path"]).resolve().as_uri() + "?mode=rw", uri=True)) as src:
        with contextlib.closing(sqlite3.connect(folder / "replay-backup.sqlite3")) as dst:
            src.backup(dst)
    return data


def inventory(folder):
    args = ["journalctl", "--user", "-b", "--no-pager", "-o", "json"]
    for service in SERVICES:
        args += ["-u", service]
    journal = command(folder, "services-journal.jsonl", args)
    logind = command(folder, "logind-journal.jsonl", ["journalctl", "-b", "-u", "systemd-logind", "--no-pager", "-o", "json"])
    for name, cmd in [
        ("units.txt", ["systemctl", "--user", "cat", *SERVICES]),
        ("status.txt", ["systemctl", "--user", "status", *SERVICES, "--no-pager"]),
        ("dependencies.txt", ["systemctl", "--user", "list-dependencies", "simugw-processing", "--no-pager"]),
        ("enabled-user-units.txt", ["systemctl", "--user", "list-unit-files", "--state=enabled", "--no-pager"]),
        ("user-default-target.txt", ["systemctl", "--user", "list-dependencies", "default.target", "--no-pager"]),
        ("linger.txt", ["loginctl", "show-user", str(os.getuid()), "-p", "Linger", "-p", "State", "-p", "Sessions"]),
        ("ports.txt", ["ss", "-ltnp"]),
        ("system-services.txt", ["systemctl", "list-units", "--type=service", "--state=running", "--no-pager"]),
        ("boot.txt", ["journalctl", "--list-boots", "--no-pager"]),
        ("user-manager.txt", ["systemctl", "show", f"user@{os.getuid()}.service"]),
        ("system-state.txt", ["systemctl", "is-system-running"]),
        ("failed-units.txt", ["systemctl", "--failed", "--no-pager"]),
        ("sessions.txt", ["loginctl", "list-sessions", "--no-pager"]),
        ("versions.txt", [str(ROOT / ".venv/bin/python"), "-m", "pip", "list", "--format=freeze"]),
        ("system-python.txt", ["python3", "--version"]),
        ("os.txt", ["cat", "/etc/os-release"]),
        ("mount.txt", ["findmnt", "-T", str(ROOT)]),
        ("certificate.txt", ["openssl", "x509", "-in", ".local/runtime/server.crt", "-noout", "-dates", "-ext", "subjectAltName"]),
        ("certificate-verify.txt", ["openssl", "verify", "-CAfile", ".local/runtime/mock-ca.crt", "-verify_ip", "127.0.0.1", ".local/runtime/server.crt"]),
    ]:
        command(folder, name, cmd)
    state = {s: properties(["systemctl", "--user", "show", s]) for s in SERVICES}
    save(folder / "service-properties.json", state)
    linger = properties(["loginctl", "show-user", str(os.getuid()), "-p", "Linger"])["Linger"]
    events = [json.loads(line) for line in journal.stdout.splitlines() if line.startswith("{")]
    sessions = [json.loads(line) for line in logind.stdout.splitlines() if line.startswith("{")]
    return state, linger, events, sessions, journal.returncode == logind.returncode == 0


def smoke(folder, config, results):
    credentials = json.loads(Path(".local/runtime/credentials.json").read_text())
    received, clients, expected = [], [], []
    log_path = Path(config["logging"]["log_path"])
    offset = log_path.stat().st_size if log_path.exists() else 0

    def connect(user, server=False, topic=None, handler=None, password=None):
        section = config["server_mqtt" if server else "local_mqtt"]
        client = Connection(section["host"], section["port"], user,
                            credentials.get(user) if password is None else password,
                            section["ca_cert_path"] if server else None, handler, topic)
        clients.append(client)
        if not client.start(5):
            raise RuntimeError("MQTT connection or subscription failed for " + str(user))
        return client

    def wait(predicate, seconds=8):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(.05)
        return bool(predicate())

    def events():
        if not log_path.exists():
            return []
        with log_path.open("rb") as handle:
            handle.seek(offset)
            return [json.loads(line) for line in handle if line.endswith(b"\n")]

    try:
        receiver = connect("receiver", True, config["server_mqtt"]["topic"],
                           lambda m: received.append(dict(topic=m.topic, qos=m.qos, retain=m.retain,
                                                        payload=json.loads(m.payload))))
        tls = receiver.client.socket()
        results["tls"] = dict(status="PASS", version=tls.version(),
                              verify_mode=int(tls.context.verify_mode),
                              check_hostname=tls.context.check_hostname)
        if tls.context.verify_mode != ssl.CERT_REQUIRED or not tls.context.check_hostname:
            raise RuntimeError("TLS verification is not enabled")
        nodes = {d: connect(d) for d in ("node_01", "node_02")}
        for i in range(3):
            for device, node in nodes.items():
                data = json.loads(payload(device, random.Random(os.urandom(32))))
                expected.append(data)
                if node.publish(f"node/{device}/data", json.dumps(data)) != "FORWARDED_CONFIRMED":
                    raise RuntimeError("Node publish not acknowledged")
            time.sleep(.4)
        ids = {d["message_id"] for d in expected}
        wait(lambda: len([m for m in received if m["payload"].get("message_id") in ids]) >= 6)
        matching = [m for m in received if m["payload"].get("message_id") in ids]
        exact = len(matching) == 6
        for data in expected:
            matches = [m for m in matching if m["payload"].get("message_id") == data["message_id"]]
            exact = exact and len(matches) == 1
            if len(matches) == 1:
                m = matches[0]
                exact = exact and all(m["payload"].get(k) == v for k, v in data.items())
                exact = exact and m["payload"].get("gateway_id") == config["gateway"]["id"]
                exact = exact and bool(m["payload"].get("processed_at")) and m["qos"] == 1 and not m["retain"]
        confirmed = wait(lambda: len([e for e in events() if e.get("message_id") in ids and e.get("reason_code") == "FORWARDED_CONFIRMED"]) == 6)
        results["forwarding"] = dict(status="PASS" if exact and confirmed else "FAIL", expected=6,
                                     received=len(matching), confirmed=confirmed)
        first = expected[0]
        nodes[first["device_id"]].publish(f"node/{first['device_id']}/data", json.dumps(first))
        rejected = wait(lambda: any(e.get("message_id") == first["message_id"] and e.get("reason_code") == "REPLAY_DETECTED" for e in events()))
        results["replay_live"] = "PASS" if rejected else "FAIL"
        validation_offset = len(events())
        invalid = json.loads(payload("node_01", random.Random(os.urandom(32))))
        invalid["measurements"] = {"temperature_c": 999}
        nodes["node_01"].publish("node/node_01/data", json.dumps(invalid))
        # Schema rejection occurs before the application trusts/extracts an ID.
        rejected = wait(lambda: any(e.get("device_id") == "node_01" and e.get("reason_code") == "SCHEMA_INVALID" for e in events()[validation_offset:]))
        results["validation"] = "PASS" if rejected else "FAIL"
        # The authorized identity is deliberately used on another node's topic.
        blocked = json.loads(payload("node_02", random.Random(os.urandom(32))))
        nodes["node_01"].publish("node/node_02/data", json.dumps(blocked))
        time.sleep(.7)
        results["acl_no_delivery"] = "PASS" if not any(m["payload"].get("message_id") == blocked["message_id"] for m in received) else "FAIL"
        time.sleep(.3)
        results["no_extra_forwarding"] = "PASS" if len(received) == 6 else "FAIL"
        for label, user, password in [("anonymous_denied", None, None), ("wrong_password_denied", "node_01", "invalid-" + os.urandom(16).hex())]:
            section = config["local_mqtt"]
            client = Connection(section["host"], section["port"], user, password)
            clients.append(client)
            connected = client.start(1)
            results[label] = "PASS" if not connected and client.reason is not None and client.reason.is_failure else "FAIL"
    finally:
        save(folder / "sent.json", expected)
        save(folder / "received.json", received)
        save(folder / "gateway-events.json", events())
        for client in clients:
            client.close()
    return expected


def observe(mode, folder):
    results = {}
    config = load()
    state, linger, journal, sessions, readable = inventory(folder)
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip().replace("-", "")
    results["services"] = "PASS" if all(s["ActiveState"] == "active" and s["SubState"] == "running" and s["UnitFileState"] == "enabled" for s in state.values()) else "FAIL"
    processing = state[SERVICES[2]]
    dependencies = all(s in processing["After"].split() and s in processing["Wants"].split() for s in SERVICES[:2])
    ordered = all(0 < int(state[s]["ActiveEnterTimestampMonotonic"]) <= int(processing["ExecMainStartTimestampMonotonic"]) for s in SERVICES[:2])
    results["ordering"] = "PASS" if dependencies and ordered else "FAIL"
    # Compare readiness as well as Type=simple activation with the FIRST user login.
    logins = [int(e["__MONOTONIC_TIMESTAMP"]) for e in sessions
              if e.get("USER_ID") in (str(os.getuid()), ROOT.owner())
              and e.get("CLASS", "").startswith("user") and "New session" in e.get("MESSAGE", "")]
    started = [int(e["__MONOTONIC_TIMESTAMP"]) for e in journal if '"outcome": "started"' in e.get("MESSAGE", "")]
    subscribed = any("node/+/data" in e.get("MESSAGE", "") for e in journal)
    results["subscription_journal"] = "PASS" if subscribed else "FAIL"
    # Later security probes deliberately create broker denials; startup is the
    # first application invocation through five seconds after readiness.
    startup_end = min(started) + 5_000_000 if started else float("inf")
    errors = [e for e in journal if int(e["__MONOTONIC_TIMESTAMP"]) <= startup_end and (
        int(e.get("PRIORITY", 6)) <= 4 or re.search(
        r"Traceback|\b(error|failed|failure|denied|refused)\b|CONNECT_FAILED|auth_failed", e.get("MESSAGE", ""), re.I))]
    save(folder / "startup-errors.json", errors)
    results["startup_logs"] = "PASS" if readable and journal and not errors and all(s["NRestarts"] == "0" for s in state.values()) else "FAIL"
    automatic = readable and linger == "yes" and bool(started) and bool(logins) and max(started) < min(logins)
    automatic = automatic and all(0 < int(s["ActiveEnterTimestampMonotonic"]) < min(logins) for s in state.values())
    results["unattended"] = "PASS" if automatic else ("FAIL" if logins else "NOT RUN")
    results["boot_timing"] = dict(boot_id=boot, linger=linger, first_login_us=min(logins) if logins else None,
                                  processing_ready_us=started, readable_journals=readable)
    results["system_boot"] = "PASS" if (folder / "system-state.txt").read_text().splitlines()[-1:] == ["running"] else "FAIL"
    paths = [Path(p) for p in (".venv/bin/python", "scripts/run.sh", "scripts/broker.sh",
             ".local/runtime", ".local/state", ".local/logs", ".local/runtime/credentials.json",
             ".local/runtime/gateway.env", ".local/runtime/local.passwd", ".local/runtime/server.passwd",
             ".local/runtime/server.key", ".local/runtime/server.crt", ".local/runtime/mock-ca.crt",
             config["replay"]["sqlite_path"], "config/local.acl", "config/server.acl")]
    save(folder / "paths.json", [dict(path=str(p), mode=oct(p.stat().st_mode & 0o777),
                                     uid=p.stat().st_uid, readable=os.access(p, os.R_OK)) for p in paths])
    protected = [p for p in paths if p.suffix in (".json", ".env", ".passwd", ".key") and ".local/runtime" in str(p)]
    results["protected_paths"] = "PASS" if all(p.stat().st_mode & 0o077 == 0 for p in protected) else "FAIL"
    preserved = rows(Path(config["replay"]["sqlite_path"]))
    save(folder / "replay-before-probes.json", preserved)
    prior = None
    if mode == "post":
        prior = json.loads((BASE / "prepared.json").read_text())
        if prior["boot_id"] == boot:
            results["new_boot"] = "FAIL"
            save(folder / "results.json", results)
            raise RuntimeError("Boot ID unchanged; refusing to label this a post-reboot test")
        results["new_boot"] = "PASS"
        original = json.loads((BASE / prior["folder"] / "replay-rows.json").read_text())
        results["replay_rows_preserved"] = "PASS" if {tuple(r) for r in original}.issubset({tuple(r) for r in preserved}) else "FAIL"
        # Current UTC avoids freshness rejection masking the persisted replay ID.
        probes = [r for r in original if r[2] > time.time() + 15]
        results["replay_across_boot"] = "NOT RUN"
        if probes:
            device, mid, expires = probes[0]
            creds = json.loads(Path(".local/runtime/credentials.json").read_text())
            data = json.loads(payload(device))
            data["message_id"] = mid
            logpath = Path(config["logging"]["log_path"])
            offset = logpath.stat().st_size
            client = Connection(config["local_mqtt"]["host"], config["local_mqtt"]["port"], device, creds[device])
            try:
                if not client.start():
                    raise RuntimeError("Persisted replay probe could not authenticate")
                status = client.publish(f"node/{device}/data", json.dumps(data))
                deadline = time.monotonic() + 8
                found = []
                while time.monotonic() < deadline:
                    with logpath.open("rb") as handle:
                        handle.seek(offset)
                        found = [json.loads(line) for line in handle if line.endswith(b"\n")]
                    if any(e.get("message_id") == mid and e.get("reason_code") == "REPLAY_DETECTED" for e in found):
                        results["replay_across_boot"] = "PASS" if status == "FORWARDED_CONFIRMED" else "FAIL"
                        break
                    time.sleep(.05)
                else:
                    results["replay_across_boot"] = "FAIL"
                save(folder / "persisted-replay-probe.json", dict(device=device, message_id=mid, original_expiry=expires, events=found))
            finally:
                client.close()
    try:
        with (folder / "mqtt.log").open("w") as handle, contextlib.redirect_stdout(handle):
            smoke(folder, config, results)
        snapshot(folder, config)
        # Probe-induced auth/ACL denials are expected and kept separately from startup.
        args = ["journalctl", "--user", "-b", "--no-pager", "-o", "short-monotonic"]
        for service in SERVICES:
            args += ["-u", service]
        full = command(folder, "services-after-probes.txt", args)
        previous_denials = sum("Denied PUBLISH" in e.get("MESSAGE", "") for e in journal)
        results["acl_broker_denial"] = "PASS" if full.stdout.count("Denied PUBLISH") > previous_denials else "FAIL"
        final = {s: properties(["systemctl", "--user", "show", s, "-p", "ActiveState", "-p", "SubState", "-p", "NRestarts"]) for s in SERVICES}
        save(folder / "service-final.json", final)
        results["services_remain_active"] = "PASS" if all(s["ActiveState"] == "active" and s["SubState"] == "running" and s["NRestarts"] == "0" for s in final.values()) else "FAIL"
    except Exception as exc:
        results["probe_error"] = dict(status="FAIL", error=type(exc).__name__ + ": " + str(exc))
    save(folder / "results.json", results)
    return boot, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["baseline", "prepare", "post", "regression"])
    args = parser.parse_args()
    BASE.mkdir(parents=True, exist_ok=True, mode=0o700)
    BASE.chmod(0o700)
    with (ROOT / ".local/runtime/tests.lock").open("a") as lock:
        if args.mode != "regression":
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        folder = BASE / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ") + "-" + args.mode)
        folder.mkdir(mode=0o700)
        if args.mode == "regression":
            posts = sorted(BASE.glob("*-post/results.json"))
            post = json.loads(posts[-1].read_text()) if posts else {}
            boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip().replace("-", "")
            if post.get("phase_result") != "PASS" or post.get("boot_timing", {}).get("boot_id") != boot:
                result = dict(status="NOT RUN", reason="Successful post verification required on this boot before regression")
                save(folder / "results.json", result)
                print(json.dumps(result, indent=2))
                return 1
            # The existing runner takes its own lock and restores processing/server.
            run = command_suite(folder)
            print(json.dumps(run, indent=2))
            return 0 if run["status"] == "PASS" else 1
        try:
            boot, results = observe(args.mode, folder)
        except Exception as exc:
            path = folder / "results.json"
            results = json.loads(path.read_text()) if path.exists() else {}
            results["verification_error"] = dict(status="FAIL", error=type(exc).__name__ + ": " + str(exc))
            save(path, results)
            print(json.dumps(dict(evidence=str(folder.relative_to(ROOT)), checks=results), indent=2))
            return 1
        mandatory = [v for k, v in results.items() if k not in ("unattended", "boot_timing")]
        passed = all(v == "PASS" if isinstance(v, str) else v.get("status") == "PASS" for v in mandatory)
        if args.mode == "post":
            passed = passed and results["unattended"] == "PASS"
        results["phase_result"] = "PASS" if passed else "FAIL"
        save(folder / "results.json", results)
        if args.mode == "prepare" and passed:
            save(BASE / "prepared.json", dict(boot_id=boot, folder=folder.name, linger=results["boot_timing"]["linger"],
                                             prepared_at=datetime.now(timezone.utc).isoformat()))
        print(json.dumps(dict(evidence=str(folder.relative_to(ROOT)), checks=results, functional_pass=passed), indent=2))
        return 0 if passed else 1


def command_suite(folder):
    with (folder / "regression.log").open("w") as handle:
        proc = subprocess.run(["bash", "scripts/test.sh"], stdout=handle, stderr=subprocess.STDOUT)
    for name in ("all-tests.xml", "all-tests.log", "test-results.md", "pip-check.txt", "services.log"):
        source = ROOT / ".local/reports" / name
        if source.exists():
            shutil.copy2(source, folder / name)
    xml = ET.parse(folder / "all-tests.xml").getroot()
    cases = list(xml.iter("testcase"))
    good = len(cases) == 50 and all(c.find(tag) is None for c in cases for tag in ("failure", "error", "skipped"))
    state = {s: properties(["systemctl", "--user", "show", s, "-p", "ActiveState", "-p", "SubState"]) for s in SERVICES}
    save(folder / "service-final.json", state)
    good = good and all(s["ActiveState"] == "active" and s["SubState"] == "running" for s in state.values())
    result = dict(status="PASS" if proc.returncode == 0 and good else "FAIL", exit_code=proc.returncode,
                  cases=len(cases), evidence=str(folder.relative_to(ROOT)), services=state)
    save(folder / "results.json", result)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
