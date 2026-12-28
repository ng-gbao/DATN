"""Single B15 with the archived M17.2 runner. Offline verification by default."""

import argparse
import collections
from datetime import datetime
from decimal import Decimal
import fcntl
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import sys
import threading
import time

lab = Path(__file__).resolve().parents[4] / "DATN-evidence"
tools = lab / "M17-2/tools"
root = lab / "M17-3"
e = root / "evidence" / "01-m2-inbox"
sys.path.insert(0, str(tools))
import runner as r
import extensions
from analyze import lines, load_influx, REGISTRY, clock_uncertainty
from inventory import check

row = dict(
    id="01-m2-inbox",
    group="sweep",
    scenario="clean",
    rep="1",
    model="m1",
    trace="1",
    experiment_variant="M2",
    devices="1",
    valid="1",
    rate="1",
    warm="0",
    offer="1",
    idle="0",
    drain_max="90",
    seed="20261228",
)
overlay = """services:
  consumer:
    environment:
      STATUS_INTERVAL: "1"
  influx:
    networks:
      storage:
        aliases: [actualdb]
  gate:
    networks:
      default:
        aliases: [influx]
      storage: {}
    image: python:3.13.9-slim-bookworm
    command: ["python","-B","/gate.py"]
    volumes:
      - GATE_FILE:/gate.py:ro
    mem_limit: 48m
    cpus: 0.25
networks:
  storage: {}
"""
snapshot = """import sqlite3,sys
db=sqlite3.connect('file:/state/m10-inbox.sqlite3?mode=ro',uri=True)
out=sqlite3.connect('/tmp/'+sys.argv[1])
db.backup(out)
out.close()
"""


def read(name):
    return json.loads((e / name).read_text())


def record(name, data):
    (e / name).write_text(json.dumps(data, indent=2))


def events(rows, key):
    return [x for x in rows if x["event"] == key]


def one(rows, key):
    (item,) = events(rows, key)
    return item


def rows_at(label):
    with sqlite3.connect(f"file:{e / label}.sqlite3?mode=ro", uri=True) as db:
        assert db.execute("pragma integrity_check").fetchone() == ("ok",)
        return db.execute("select device,message,line,delivered from inbox").fetchall()


def broker(label):
    return (e / (label + ".broker")).read_text()


def precondition():
    source = lines(e / "before.publisher")
    payload = json.loads(bytes.fromhex(one(source, "source_attempt")["raw_hex"]))
    mid = payload["message_id"]
    assert (
        one(source, "source_puback")["source_id"]
        == one(source, "source_attempt")["source_id"]
    )
    assert one(source, "schedule_end")["unconfirmed"] == []
    assert not read("before-pending.json")
    gt = lines(e / "before.gateway")
    obs = one(gt, "transport_observation")
    clean = one(gt, "forward_cleanup_commit")
    assert obs["application_id"] == mid and obs["result"] == "FORWARDED_CONFIRMED"
    assert 0 < obs["puback_ns"] <= clean["monotonic_ns"] and clean["depth_after"] == 0
    st = lines(e / "before.server")
    commit = one(st, "server_commit")
    ack = one(st, "server_subscriber_ack")
    assert (
        commit["reason"] == "ACCEPTED"
        and commit["application_id"] == ack["application_id"] == mid
    )
    assert obs["uplink_digest"] == commit["uplink_digest"] == ack["uplink_digest"]
    assert commit["monotonic_ns"] <= ack["monotonic_ns"]
    assert events(st, "influx_retry") and not events(st, "influx_http_success")
    assert not events(st, "inbox_delivered_commit")
    device, message, line, delivered = rows_at("before")[0]
    assert len(rows_at("before")) == 1 and (device, message, delivered) == (
        payload["device_id"],
        mid,
        0,
    )
    assert mid in line and not load_influx(e / "before.csv")
    log = broker("before")
    client = read("config.json")["run"] + "-consumer"
    assert "Sending SUBACK to " + client in log
    assert (
        len(re.findall(r"Received PUBACK from " + re.escape(client) + r" \(", log)) == 1
    )
    assert "Sending PUBLISH to " + client + " (d0, q1," in log
    assert all(
        x["status"] == 503 and not x["released"] for x in lines(e / "before.gate")
    )
    assert lines(e / "before.gate")
    return payload


def verify():
    for sidecar in e.glob("*.remote-sha256"):
        assert (
            hashlib.sha256((e / sidecar.stem).read_bytes()).hexdigest()
            == sidecar.read_text().split()[0]
        )
    assert len(list(e.glob("*.remote-sha256"))) == 6
    assert read("before-publish-effective-config.json")["server_mqtt"]["qos"] == 1
    assert not events(lines(e / "old.trace"), "inbox_delivered_commit")
    assert not events(lines(e / "old.trace"), "influx_http_success")
    assert (
        one(lines(e / "before.gateway"), "outbox_commit")["monotonic_ns"]
        <= one(lines(e / "before.gateway"), "forward_attempt")["monotonic_ns"]
    )
    payload = precondition()
    mid = payload["message_id"]
    before, after = read("old.json"), read("new.json")
    assert before["pid"] != after["pid"] and before["pid"] > 0 and after["pid"] > 0
    assert before["volume"] and before["volume"] == after["volume"]
    assert before["consumer"][0] == after["consumer"][0]
    assert before["consumer"][1] != after["consumer"][1]
    for name in ("broker", "influx", "gate"):
        assert before[name] == after[name]
    assert rows_at("reopened") == rows_at("before")
    assert rows_at("final") == [(*rows_at("before")[0][:3], 1)]
    assert read("gateway-preserved-pending.json")["pending"] == 0
    for name in ("gateway-trace.status.json", "server-trace.status.json", "old.status"):
        s = read(name)
        assert s["errors"] == s["dropped"] == 0
    st = lines(e / "server-trace.jsonl")
    old = lines(e / "old.trace")
    if st[: len(old)] != old:
        st = old + st
    assert len(events(st, "server_receive")) == len(events(st, "server_commit")) == 1
    success = one(st, "influx_http_success")
    done = one(st, "inbox_delivered_commit")
    assert done["application_id"] == success["application_id"] == mid
    assert success["status"] == 204 and success["monotonic_ns"] <= done["monotonic_ns"]
    attempts = lines(e / "final.gate")
    assert len(attempts) == len(events(st, "influx_write_attempt"))
    assert len(set(x["digest"] for x in attempts)) == 1
    assert [x["status"] for x in attempts] == [503] * (len(attempts) - 1) + [204]
    assert sum(x["released"] for x in attempts) == 1
    assert (
        hashlib.sha256(rows_at("before")[0][2].encode()).hexdigest()
        == attempts[-1]["digest"]
    )
    assert len(events(st, "influx_retry")) == len(attempts) - 1
    assert len(events(lines(e / "publisher.jsonl"), "source_attempt")) == 1
    assert len(events(lines(e / "gateway-trace.jsonl"), "forward_attempt")) == 1
    points = load_influx(e / "influx.csv")
    assert list(points) == [(payload["device_id"], mid)]
    fields = points[payload["device_id"], mid]
    assert collections.Counter(p["_field"] for p, _ in fields) == collections.Counter(
        [
            *payload["measurements"],
            "source_message_id",
            "source_timestamp",
            "processed_at",
        ]
    )
    for point, dtype in fields:
        name, value = point["_field"], point["_value"]
        assert datetime.fromisoformat(point["_time"]) == datetime.fromisoformat(
            payload["timestamp"]
        )
        if name == "source_message_id":
            assert value == mid
        elif name == "source_timestamp":
            assert value == payload["timestamp"]
        elif name == "processed_at":
            assert f'processed_at="{value}"' in rows_at("final")[0][2]
        elif name in payload["measurements"]:
            assert dtype == ("long" if REGISTRY[name] == "integer" else "double")
            assert Decimal(value) == Decimal(str(payload["measurements"][name]))
    log = broker("final")
    client = read("config.json")["run"] + "-consumer"
    assert broker("reopened").startswith(broker("before"))
    assert log.startswith(broker("reopened"))
    assert log.count("Sending PUBLISH to " + client + " ") == 1
    assert log.count("Received DISCONNECT from " + client) == 1
    assert log.count("Received PUBACK from " + client + " ") == 1
    sent = re.search(
        r"Sending PUBLISH to " + re.escape(client) + r" \(d0, q1, r0, m(\d+),", log
    )
    assert sent and "Received PUBACK from " + client + " (Mid: " + sent[
        1
    ] + ", RC:0)" in broker("before")
    assert broker("reopened").count("Sending CONNACK to " + client + " (1, 0)") == 1
    assert log.count("Sending SUBACK to " + client) == 2
    assert "Sending CONNACK to " + client + " (1, 0)" in log
    assert read("stopped.json")["ExitCode"] == 0
    assert not load_influx(e / "initial.csv") and not load_influx(e / "reopened.csv")
    assert len(lines(e / "reopened.gate")) > len(lines(e / "before.gate"))
    assert lines(e / "reopened.gate") == attempts[:-1]
    assert all(not x["released"] for x in attempts[:-1])
    assert not events(st, "inbox_quarantine")
    assert len(events(st, "server_commit")) == sum(
        x.get("reason") == "ACCEPTED" for x in events(st, "server_commit")
    )
    assert not read("collection.json")
    assert all(x["production_pending"] == 0 for x in lines(e / "pi-samples.jsonl"))
    assert events(lines(e / "phases.jsonl"), "isolated_cleanup_verified")
    assert lines(root / "evidence/production-watch-continuation.jsonl")
    assert all(
        x["healthy"] and x["consumer"]["pending"] == 0
        for x in lines(root / "evidence/production-watch-continuation.jsonl")
    )
    for flight in ("flight", "postflight"):
        report = read(root / flight / "inventory.json")
        assert report["pi_pending"] == 0 and report["production"]["healthy"]
        assert report["production"]["consumer"]["pending"] == 0
    for phase in ("before", "during", "after"):
        assert (
            sum(
                clock_uncertainty(e / f"clock-{host}-{phase}.txt")
                for host in ("pi", "ubuntu")
            )
            < 250
        )
    assert read("timing.json")["recovery_s"] <= 90
    return dict(
        status="PASS",
        attempts=len(attempts),
        blocked=len(attempts) - 1,
        success=1,
        duplicate=0,
        delivered=1,
        pending=0,
        points=1,
        broker_puback=1,
        session_present=1,
        **read("timing.json"),
    )


def adapt(fn, old, new, end=None):
    import textwrap

    code = textwrap.dedent(inspect.getsource(fn))
    if end:
        code = code[: code.index(end)]
    assert old in code
    space = {}
    exec(compile(code.replace(old, new), fn.__name__, "exec"), fn.__globals__, space)
    return space[fn.__name__]


def prepare(run):
    # The frozen helper restricts project labels and cohort size to its original campaign.
    prefix = "m10-m11-m172-"
    assert run.run == prefix.replace("172", "173") + "01-a1"
    for name in ("install", "scoped_cleanup"):
        fn = getattr(extensions, name)
        setattr(extensions, name, adapt(fn, prefix, prefix.replace("172", "173")))
    start = adapt(extensions.begin, "in (120,600)", "==1")
    sys.modules["inventory"].ROOT = root
    run.launch = adapt(
        r.Run.publish, "def publish", "def publish", "    begin=time.monotonic()"
    )
    override = e / "compose.override.yaml"
    gate = Path(__file__).with_name("gate.py")
    override.write_text(overlay.replace("GATE_FILE", str(gate)))
    run.compose.extend(["-f", override])
    original = r.command

    def provision(argv, *args, **kwargs):
        result = original(argv, *args, **kwargs)
        if len(argv) > 1 and argv[1] == r.M10 / "provision.py":
            assert argv[2] == run.runtime
            with (run.runtime / "broker/broker.conf").open("a") as f:
                f.write("\nlog_dest stdout\nlog_type all\n")
        return result

    r.command = provision
    return start


def exercise(run):
    def docker(*args):
        return r.output([*run.compose, *args], timeout=12)

    def wait(test, deadline, reason):
        while time.monotonic() < deadline:
            run.guard()
            if test():
                assert time.monotonic() < deadline, reason
                return
            time.sleep(0.25)
        raise TimeoutError(reason)

    def logs(label):
        for service, suffix in (("broker", "broker"), ("gate", "gate")):
            (e / (label + "." + suffix)).write_text(
                docker("logs", "--no-log-prefix", service)
            )

    def identity(label):
        info = {}
        for service in ("broker", "consumer", "influx", "gate"):
            cid = docker("ps", "-q", service).strip()
            assert cid
            data = json.loads(r.output(["docker", "inspect", cid]))[0]
            assert data["Config"]["Labels"]["com.docker.compose.project"] == run.unit
            assert data["State"]["Running"]
            info[service] = [cid, data["State"]["StartedAt"], data["State"]["Pid"]]
            if service == "consumer":
                info["pid"] = data["State"]["Pid"]
                (info["volume"],) = [
                    v["Name"] for v in data["Mounts"] if v["Destination"] == "/state"
                ]
                assert info["volume"].startswith(run.unit + "_")
                assert (
                    "MQTT_CLIENT_ID=" + run.run + "-consumer" in data["Config"]["Env"]
                )
                assert "INFLUX_URL=http://influx:8086" in data["Config"]["Env"]
        record(label + ".json", info)
        return info

    def copy(name, dest):
        r.command(["docker", "cp", f"{run.unit}-consumer-1:/state/{name}", e / dest])

    def backup(label):
        docker("exec", "-T", "consumer", "python", "-c", snapshot, label)
        r.command(
            [
                "docker",
                "cp",
                f"{run.unit}-consumer-1:/tmp/{label}",
                e / (label + ".sqlite3"),
            ]
        )
        assert len(rows_at(label)) == 1

    def query(label):
        with (
            (tools / "query.py").open() as src,
            (e / (label + ".csv")).open("w") as dst,
        ):
            r.command(
                [*run.compose, "exec", "-T", "consumer", "python", "-"],
                stdin=src,
                stdout=dst,
            )
        return load_influx(e / (label + ".csv"))

    old = identity("old")
    logs("initial")
    assert not lines(e / "initial.gate")
    assert "Sending SUBACK to " + run.run + "-consumer" in broker("initial")
    assert not query("initial")
    assert run.server()["quarantined"] == 0
    assert (
        r.output(
            [
                *run.compose,
                "exec",
                "-T",
                "consumer",
                "python",
                "-c",
                "import sqlite3;print(sqlite3.connect('file:/state/m10-inbox.sqlite3?mode=ro',uri=True).execute('select count(*) from inbox').fetchone()[0])",
            ]
        ).strip()
        == "0"
    )
    run.phase("armed")
    until = time.monotonic() + 30
    run.launch(run)
    wait(lambda: run.publisher.poll() is not None, until, "publisher")
    assert run.publisher.returncode == 0
    run.phase("publisher_exit")
    run.publisher_lease_stop.set()
    run.clock("during")

    def held():
        status = run.server()
        assert not status.get("quarantined")
        if not status.get("mqtt_ready") or status.get("pending") != 1:
            return False
        copy("server-trace.jsonl", "before.server")
        return bool(events(lines(e / "before.server"), "influx_retry"))

    wait(held, until, "pending/retry")
    r.export(r.SSH, run.pi_path + "/publisher.jsonl", e / "before.publisher")

    def flushed():
        r.export(r.SSH, run.pi_path + "/gateway-trace.jsonl", e / "before.gateway")
        return bool(events(lines(e / "before.gateway"), "transport_observation"))

    wait(flushed, until, "Gateway PUBACK")
    assert not run.pending_snapshot("before")
    backup("before")
    assert not query("before")
    logs("before")
    precondition()
    run.guard()
    assert time.monotonic() <= until
    run.phase("preconditions_verified")
    deadline = time.monotonic() + 30
    run.run_compose("stop", "-t", "8", "consumer", timeout=12)
    record(
        "stopped.json",
        json.loads(
            r.output(["docker", "inspect", "-f", "{{json .State}}", old["consumer"][0]])
        ),
    )
    assert read("stopped.json")["ExitCode"] == 0 and not read("stopped.json")["Running"]
    copy("server-trace.jsonl", "old.trace")
    copy("server-trace.status.json", "old.status")
    run.run_compose("start", "consumer", timeout=12)
    wait(lambda: run.server().get("mqtt_ready"), deadline, "reconnect")
    new = identity("new")
    assert new["pid"] != old["pid"] and new["volume"] == old["volume"]
    assert all(old[k] == new[k] for k in ("broker", "gate", "influx"))
    assert old["consumer"][0] == new["consumer"][0]
    assert not run.server()["quarantined"]
    backup("reopened")
    assert rows_at("before") == rows_at("reopened")
    logs("reopened")
    assert broker("reopened").count("Sending SUBACK to " + run.run + "-consumer") == 2
    assert not query("reopened")
    assert not any(x["released"] for x in lines(e / "reopened.gate"))
    assert time.monotonic() <= deadline
    run.guard()
    run.phase("release")
    start = time.monotonic()
    docker("exec", "-T", "gate", "touch", "/tmp/release")

    def delivered():
        health = run.server()
        assert not health.get("quarantined")
        return (
            health.get("mqtt_ready") and health.get("pending") == 0 and query("after")
        )

    wait(delivered, start + 90, "delivery")
    backup("final")
    logs("final")
    run.phase("drain_start")
    assert rows_at("final") == [(*rows_at("before")[0][:3], 1)]
    record(
        "timing.json",
        dict(
            recovery_s=round(time.monotonic() - start, 4),
            pre_s=round(30 + deadline - 30 - until, 4),
            restart_s=round(start - (deadline - 30), 4),
        ),
    )


def campaign():
    assert __debug__ and tools.exists() and not e.exists()
    os.umask(0o077)
    with Path("/tmp/datn-m11-physical-runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        e.mkdir(mode=0o700, parents=True)
        started = time.monotonic()
        outcome = dict(status="BLOCKED", offers=0)
        run = r.Run(row, e, 1, 1, "m173")
        begin = prepare(run)
        watch = threading.Thread(target=r.production_watch, args=(root,), daemon=True)
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda s, _: r.request_stop(str(s)))
        try:
            assert not run.runtime.exists()
            assert not r.output(
                [
                    "docker",
                    "ps",
                    "-aq",
                    "--filter",
                    "label=com.docker.compose.project=" + run.unit,
                ]
            ).strip()
            assert not r.output(
                ["docker", "ps", "-q", "--filter", "name=datn-m10-"]
            ).strip()
            assert not r.output(
                [
                    "docker",
                    "volume",
                    "ls",
                    "-q",
                    "--filter",
                    "label=com.docker.compose.project=" + run.unit,
                ]
            ).strip()
            r.remote("test ! -e " + run.pi_path)
            check(root / "flight")
            watch.start()
            assert r.PRODUCTION_CHECKED.wait(12) and not r.STOP.is_set()
            run.setup()
            begin(run)
            exercise(run)
            outcome["status"] = "VERIFYING"
        finally:
            extensions.finish(run)
            errors = []
            try:
                if run.stack_started:
                    r.save(
                        e / "broker-end.log",
                        [*run.compose, "logs", "--no-log-prefix", "broker"],
                    )
                    r.save(
                        e / "gate-end.log",
                        [*run.compose, "logs", "--no-log-prefix", "gate"],
                    )
            finally:
                try:
                    errors = run.collect(False)
                    record("collection.json", errors)
                    assert not errors and not run.unsafe and not r.STOP.is_set(), (
                        "Collection or guard error"
                    )
                    assert outcome["status"] == "VERIFYING"
                    outcome.update(verify())
                finally:
                    try:
                        if (
                            run.runtime.exists()
                            and (run.runtime / "pi/.m10-experiment").exists()
                        ):
                            extensions.scoped_cleanup(run)
                        check(root / "postflight")
                    finally:
                        r.STOP.set()
                        if watch.is_alive():
                            watch.join(12)
                        outcome["offers"] = len(
                            events(lines(e / "publisher.jsonl"), "source_attempt")
                        )
                        outcome["elapsed_s"] = round(time.monotonic() - started, 3)
                        if outcome["status"] != "PASS" and any(
                            x["event"] == "preconditions_verified"
                            for x in lines(e / "phases.jsonl")
                        ):
                            outcome["status"] = "FAIL"
                        record("summary.json", outcome)
                        print(outcome, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved-once", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        sys.exit("Assertions required")
    if args.approved_once:
        assert (
            not (root / "evidence").exists() and not (root / "EVIDENCE.sha256").exists()
        )
        campaign()
    else:
        print(verify())
