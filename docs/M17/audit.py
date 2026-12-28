"""Run from DATN root. Never export message identifiers."""

import csv
import gzip
import statistics
import sqlite3
import tempfile
import shutil
import hashlib
import json
from pathlib import Path

out = Path("docs/M17")
private = Path("../DATN-evidence")
reports = private / "Gateway/.local/reports"
live = private / "M15-Lite/live99/evidence"


def read(path):
    path = Path(path)
    return open(path) if path.exists() else gzip.open(str(path) + ".gz", "rt")


def rows(path):
    with read(path) as stream:
        return list(csv.DictReader(stream))


def events(path, name):
    with read(path / (name + ".jsonl")) as stream:
        yield from map(json.loads, stream)


def save(name, data):
    with (out / f"m17_1_{name}.csv").open("w") as stream:
        writer = csv.DictWriter(stream, list(data[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def obj(path):
    return json.loads(path.read_text())


def snapshot(file, query):
    # SQLite may touch shared memory even on a reader. Use a disposable WAL copy.
    with tempfile.TemporaryDirectory() as tmp:
        for source in (file, Path(str(file) + "-wal")):
            if source.exists():
                shutil.copyfile(source, Path(tmp) / source.name)
        db = sqlite3.connect(Path(tmp) / file.name)
        try:
            assert db.execute("pragma integrity_check").fetchone() == ("ok",)
            return set(db.execute(query))
        finally:
            db.close()


def reconciliation(path, status, expected):
    trace = list(events(path, "gateway-trace"))
    original = {r[-1] for r in csv.reader((path / "influx.csv").open()) if r}
    committed = {e["application_id"] for e in trace if e["event"] == "outbox_commit"}
    target = committed - original
    assert len(target) == expected
    assert len(committed) == (1492 if expected == 102 else 630)
    attempts = [
        e
        for e in events(path, "publisher")
        if e["event"] == "source_attempt" and e.get("application_id") in target
    ]
    assert len(attempts) == expected
    assert (
        len(
            [
                e
                for e in trace
                if e["event"] == "outbox_commit" and e.get("application_id") in target
            ]
        )
        == expected
    )
    assert {
        e.get("application_id")
        for e in trace
        if e["event"] == "application_decision" and e.get("reason") == "ACCEPTED"
    } >= target
    assert all(e["category"] == "valid" for e in attempts)
    ack = {
        e["source_id"]
        for e in events(path, "publisher")
        if e["event"] == "source_puback"
    }
    assert all(e["source_id"] in ack for e in attempts)
    ids = {
        e["occurrence_id"]: e["application_id"]
        for e in trace
        if e.get("application_id") in target and e.get("occurrence_id")
    }
    assert set(ids.values()) == target
    assert original.issuperset({r[1] for r in obj(path / "inbox.json")})
    assert not any(
        e.get("application_id") in target
        for e in trace
        if e["event"] in ("forward_attempt", "uplink_result", "forward_cleanup_commit")
    )

    def count(name, reason=None):
        return len(
            {
                ids[e["occurrence_id"]]
                for e in trace
                if e["event"] == name
                and e.get("occurrence_id") in ids
                and (not reason or e.get("reason") == reason)
            }
        )

    inbox = obj(path / "inbox.json")
    database = next(path.glob("*.sqlite3"))
    db_rows = snapshot(database, "select message, delivered from inbox")
    assert db_rows == {(r[1], r[3]) for r in inbox}
    assert len({x["application_id"] for x in attempts}) == expected
    assert not target & {
        e.get("application_id")
        for e in events(path, "server-trace")
        if e["event"]
        in ("server_commit", "influx_http_success", "inbox_delivered_commit")
    }
    pending = None
    if status == "manual_restore":
        incident = path.parent / "incident-05"
        backup = incident / "gateway-preserved.sqlite3"
        assert (
            hashlib.sha256(backup.read_bytes()).hexdigest()
            == (incident / "gateway-preserved.sqlite3.remote-sha256")
            .read_text()
            .split()[0]
        )
        assert {x[0] for x in snapshot(backup, "select id from outbox")} == target
        assert {
            x["uuid"] for x in obj(incident / "pending-outbox.json")["pending_rows"]
        } == target
        assert {
            x["application_id"]
            for x in events(new / "pending-recovery", "gateway-trace")
            if x["event"] == "forward_attempt"
        } == target
        pending = expected
        final = new / "pending-recovery/original-timestamp-influx.csv"
    else:
        replay = reports / "g10-replay-20261220T161506Z"
        assert {x["application_id"] for x in events(replay, "replay-source")} == target
        final = replay / "evidence/replay-attempt-01/influx.csv"
    with final.open() as f:
        assert {r[-1] for r in csv.reader(f) if r and len(r[-1]) == 36} == target
    assert not target & {x[0] for x in db_rows}
    assert len(db_rows) == (1390 if expected == 102 else 558)
    assert {x[0] for x in db_rows} == committed - target
    assert all(delivered == 1 for _, delivered in db_rows)
    assert (
        count("forward_attempt")
        == count("uplink_result")
        == count("forward_cleanup_commit")
        == 0
    )
    assert len(committed - target) == len(db_rows)
    return dict(
        run=trace[0]["run_id"],
        disposition=status,
        valid_source_ack_commit=expected,
        attempt_seen=count("forward_attempt"),
        confirmed_seen=count("uplink_result", "FORWARDED_CONFIRMED"),
        cleanup_seen=count("forward_cleanup_commit"),
        inbox_present=len(target & {x[1] for x in inbox}),
        delivered_flag=len(target & {x[1] for x in inbox if x[3]}),
        original_influx=0,
        backup_pending=pending,
        separate_sink_M14=expected,
    )


old = reports / "m11-finalization-20261217T180004Z"
new = reports / "m12-resume-20261221/evidence"
history = [
    reconciliation(
        old / "evidence/attempts/sweep-two-1-m1/attempt-01", "unknown_original", 102
    ),
    reconciliation(new / "historical-aborted/05-m2-target-b", "manual_restore", 72),
]
ledger = rows("docs/M14/m14_history.csv")
assert {
    x["disposition"]: int(x["count"]) for x in rows("docs/M16/history_counts.csv")
} == {
    state: sum(r["disposition"] == state for r in ledger)
    for state in {r["disposition"] for r in ledger}
}
assert len(ledger) == 2153
for record in history:
    assert (
        sum(
            r["run"] == record["run"] and r["disposition"] == record["disposition"]
            for r in ledger
        )
        == record["valid_source_ack_commit"]
    )
network = rows("docs/M15/m15_network.csv")


def verify_direction(run, values):
    for offset, phase in [(0, "all"), (2, "offer")]:
        for j, d in enumerate(["up", "down"]):
            assert values[offset + j] == sum(
                int(r["ip_bytes"])
                for r in network
                if r["run"] == run and r["phase"] == phase and r["direction"] == d
            )


traffic = rows("results/m11/traffic-results.csv")
resources = rows("docs/M15/m15_resources.csv")
index = {x["label"]: x for x in rows("docs/M15/m15_evidence_index.csv")}
cost = []
sources = []
cpu = []


def packets(path, start, end, cutoff, error=0):
    totals = [0] * 8

    with read(path / "ip-headers.csv") as f:
        for packet in csv.DictReader(f):
            stamp = int(packet["epoch_ns"])

            direction = ["up", "down"].index(packet["direction"])
            if start <= stamp and abs(stamp - cutoff) <= error:
                totals[6 + int(stamp > cutoff)] += int(packet["ip_bytes"])
            for j, include in enumerate(
                [True, start <= stamp < end, start <= stamp <= cutoff]
            ):
                if include:
                    totals[2 * j + direction] += int(packet["ip_bytes"])

    return totals


def measure(path, run, clock_ms):
    first = next(events(path, "publisher"))
    start = (
        first["utc_ns"]
        + first["scheduled_monotonic_ns"]
        - first["monotonic_ns"]
        + first["warm_s"] * 10**9
    )
    end = start + first["offer_s"] * 10**9
    last = max(
        x["utc_ns"]
        for x in events(path, "gateway-trace")
        if x["event"] == "forward_cleanup_commit"
    )
    total = index[run]["all_including_warm"]
    writes = [
        x
        for x in events(path, "server-trace")
        if x["event"] == "inbox_delivered_commit"
    ]
    assert len({x["application_id"] for x in writes}) == int(total)
    cutoff = max(last, max(x["utc_ns"] for x in writes))
    settled = next(
        x["utc_ns"] for x in events(path, "phases") if x["event"] == "drain_settled"
    )
    assert settled > cutoff + round(float(clock_ms) * 1e6)
    values = packets(path, start, end, cutoff, round(float(clock_ms) * 1e6))
    samples = [x for x in events(path, "pi-samples") if x.get("processes")]

    def usage(x):
        return int(x["processes"][0]["counters"]["cpu.stat"].split()[1])

    assert len({x["processes"][0]["cgroup"] for x in samples}) == 1
    assert all(len({p["cgroup"] for p in x["processes"]}) == 1 for x in samples)
    assert all(
        x["processes"][0]["counters"]["cpu.stat"].startswith("usage_usec ")
        for x in samples
    )
    assert all(
        x["monotonic_ns"] < y["monotonic_ns"] and x["utc_ns"] < y["utc_ns"]
        for x, y in zip(samples, samples[1:])
    )
    assert all(usage(b) >= usage(a) for a, b in zip(samples, samples[1:]))
    selected = [x for x in samples if start <= x["utc_ns"] <= cutoff]
    assert len(selected) > 1
    assert min(values) >= 0
    assert sum(values[4:6]) <= sum(values[:2])
    for item in resources:
        if item["run"] != run or item["host"] != "pi":
            continue
        ticks = [
            (x, y)
            for x in samples
            for y in x["processes"]
            if str(y["pid"]) == item["pid"]
            and "user_ticks" in y
            and (item["window"] == "full" or start <= x["utc_ns"] < end)
        ]
        assert len(ticks) >= 2
        assert len({p["comm"] for _, p in ticks}) == 1
        for key in ("user_ticks", "system_ticks"):
            assert all(b[1][key] >= a[1][key] for a, b in zip(ticks, ticks[1:]))
        a, first_proc = ticks[0]
        b, last_proc = ticks[-1]
        if item["window"] == "offer":
            item["left_ms"] = (a["utc_ns"] - start) / 1e6
            item["right_ms"] = (end - b["utc_ns"]) / 1e6
        for key, col in [
            ("user_ticks", "user_cpu_s"),
            ("system_ticks", "system_cpu_s"),
        ]:
            assert (
                abs(
                    (last_proc[key] - first_proc[key]) / a.get("ticks_hz", 100)
                    - float(item[col])
                )
                < 1e-6
            )
    a, b = selected[0], selected[-1]
    seconds = (b["monotonic_ns"] - a["monotonic_ns"]) / 1e9

    def cpu_stat(sample):
        return dict(
            line.split()
            for line in sample["processes"][0]["counters"]["cpu.stat"].splitlines()
        )

    first_stat, last_stat = cpu_stat(a), cpu_stat(b)
    user, system = [
        (int(last_stat[k]) - int(first_stat[k])) / 1e6
        for k in ("user_usec", "system_usec")
    ]
    consumed = (usage(b) - usage(a)) / 1e6
    assert abs(user + system - consumed) < 0.01
    cpu.append(
        dict(
            run=run,
            host="pi",
            role="service_cgroup",
            pid="",
            window="to_commit_inner",
            seconds=seconds,
            user_cpu_s=user,
            system_cpu_s=system,
            cpu_s=consumed,
            percent_one_core=100 * consumed / seconds,
            rss_peak_kib="",
            cgroup_peak_bytes="",
            left_ms=(a["utc_ns"] - start) / 1e6,
            right_ms=(cutoff - b["utc_ns"]) / 1e6,
            cpu_s_per_full_uuid="",
        )
    )
    return values[:6], start, end, cutoff, int(total), values[6:]


def provenance(path, run, milestone):
    cfg = obj(path / "config.json")
    model = cfg.get("experiment_variant", run.split("-")[-1]).upper()
    effective = path / "before-publish-effective-config.json"
    policy = obj(effective) if effective.exists() else {}
    box = policy.get("outbox", {})
    rate = policy.get("rate_limit", {})
    if policy:
        assert policy["server_mqtt"]["publish_ack_timeout_seconds"] == 10
        assert bool(box.get("attempt_start_pacing")) == (model == "M2")
        assert [
            rate["tokens_per_second"],
            rate["burst_capacity"],
            box["max_per_second"],
            box["retry_initial_seconds"],
            box["retry_max_seconds"],
        ] == [5, 10, 10, 1, 16]
        checks = (
            (path / "before-publish-source-verification.txt").read_text().splitlines()
        )
        assert checks and all(x.endswith("OK") for x in checks)
    attempt = cfg["run"]
    if run in index:
        assert index[run]["verification"] == "PASS"
        assert index[run]["image"] == cfg["consumer_image_id"]
        assert (
            index[run]["attempt"] == attempt
            and index[run]["commit"] == cfg["source_commit"]
        )
    assert cfg["id"] == run
    assert policy or milestone == "M11"
    assert not policy or (
        policy["local_mqtt"]["qos"] == policy["server_mqtt"]["qos"] == 1
    )
    sources.append(
        dict(
            id=run,
            attempt=attempt,
            milestone=milestone,
            scenario=cfg.get("scenario", run.rsplit("-", 1)[0]),
            model=model,
            rate_device=cfg["rate"],
            devices=cfg["devices"],
            warm_s=cfg["warm"],
            offer_s=cfg["offer"],
            seed=cfg["seed"],
            cohort=cfg.get("management_cohort", ""),
            epoch=cfg.get("execution_epoch", ""),
            commit=cfg.get("source_commit", ""),
            tree=cfg.get("source_tree", ""),
            image=cfg.get("consumer_image_id", ""),
            effective_sha256=hashlib.sha256(effective.read_bytes()).hexdigest()
            if policy
            else "",
            tokens_s=rate.get("tokens_per_second"),
            burst=rate.get("burst_capacity"),
            cap_s=box.get("max_per_second"),
            retry_s=box.get("retry_initial_seconds"),
            retry_max_s=box.get("retry_max_seconds"),
            start_pacing=box.get("attempt_start_pacing"),
            qos_local=policy.get("local_mqtt", {}).get("qos"),
            qos_server=policy.get("server_mqtt", {}).get("qos"),
            ack_timeout_s=policy.get("server_mqtt", {}).get(
                "publish_ack_timeout_seconds"
            ),
            source=str(path.relative_to(private)),
        )
    )
    return cfg


for row in rows("docs/M14/m14_runs.csv") + rows("docs/M15/m15_live_runs.csv"):
    recent = "id" not in row
    run = row.get("id", row["run"])
    path = live / run if recent else reports / row["path"]
    cfg = provenance(path, run, "M15" if recent else row["path"].split("-")[0].upper())
    assert sources[-1]["model"] in {"M0", "M1", "M2"}
    assert sources[-1]["attempt"] == (index[run]["attempt"] if recent else row["run"])
    start = end = cutoff = None
    margins = [None, None]
    capture = (path / "capture.txt").read_text()
    assert "wlan0" in capture
    assert (path / "capture-command.txt").read_text().strip().endswith("port 18887")
    drops = [
        int(line.split()[0])
        for line in capture.splitlines()
        if "packets dropped by kernel" in line
    ]
    if recent:
        values, start, end, cutoff, unique, margins = measure(
            path, run, row["crosshost_bound_ms"]
        )
        offered, stored, offer, total = map(
            int,
            [
                row["offered"],
                row["influx_unique"],
                row["ipv4_offer_bytes"],
                row["ipv4_total_bytes"],
            ],
        )
        verify_direction(run, values)
        assert not int(row["network_capture_drops"])
        for item in resources:
            if item["run"] == run:
                assert (
                    abs(
                        float(item["cpu_s"])
                        - float(item["user_cpu_s"])
                        - float(item["system_cpu_s"])
                    )
                    < 1e-6
                )
                denominator = (
                    float(item["cpu_s"]) / unique if item["window"] == "full" else ""
                )
                cpu.append(
                    {
                        "left_ms": "",
                        "right_ms": "",
                        **item,
                        "cpu_s_per_full_uuid": denominator,
                    }
                )
    else:
        offered, stored, offer, total, unique = map(
            int,
            [
                row["offer"],
                row["stored"],
                row["offer_ip"],
                row["capture_ip"],
                row["capture_unique"],
            ],
        )
        values = (
            [
                sum(
                    int(x["ip_bytes"])
                    for x in traffic
                    if x["id"] == run and x["phase"] in phases and x["direction"] == d
                )
                for phases in [("all",), ("offer", "outage")]
                for d in ("up", "down")
            ]
            if not run[:2].isdigit()
            else [None] * 4
        )
        if run[:2].isdigit():
            timing = next(events(path, "publisher"))
            start = (
                timing["utc_ns"]
                + timing["scheduled_monotonic_ns"]
                - timing["monotonic_ns"]
                + timing["warm_s"] * 10**9
            )
            end = start + timing["offer_s"] * 10**9
            values = packets(path, start, end, 0)[:4]
        values.extend([None, None])
        cpu.append(
            dict(
                run=run,
                host="pi",
                role="python",
                pid="",
                window="pid",
                seconds=row["pid_window_s"],
                user_cpu_s="",
                system_cpu_s="",
                cpu_s=row["pi_python_full_s"],
                percent_one_core=row["cpu_pct_core"],
                rss_peak_kib=row["rss_max_kib"],
                cgroup_peak_bytes=row["cg_max_B"],
                left_ms="",
                right_ms="",
                cpu_s_per_full_uuid=row["cpu_per_capture_unique"],
            )
        )
    up, down, ou, od, wu, wd = values
    assert drops == [0] and up + down == total and ou + od == offer, run
    work = wu + wd if recent else None
    cost.append(
        dict(
            run=run,
            source_offer_B=row.get("offer_bytes"),
            forward_offer_B=row.get("forward_offer_B"),
            envelope_delta_B=row.get("overhead_vs_raw_B"),
            capture_drops=drops[0],
            offered=offered,
            accepted=row["accepted"],
            stored=stored,
            full_unique=unique,
            offer_up_B=ou,
            offer_down_B=od,
            offer_B=offer,
            offer_B_per_sent=offer / offered,
            offer_B_per_stored=offer / stored,
            all_up_B=up,
            all_down_B=down,
            all_B=total,
            all_B_per_unique=total / unique,
            start_ns=start,
            end_ns=end,
            commit_ns=cutoff,
            edge_before_B=margins[0],
            edge_after_B=margins[1],
            work_up_B=wu,
            work_down_B=wd,
            work_B=work,
            work_B_per_stored=work / stored if recent else None,
            clock_ms=row.get("bound_ms", row.get("crosshost_bound_ms")),
        )
    )
assert len(sources) == len(cost) == 51
for run in ["07-m2-outage", "08-m2-restart"]:
    provenance(new / run, run, "M12")
provenance(live / "13-m2-window", "13-m2-window", "M15")
for parent, run, milestone in [
    (old / "evidence/attempts/sweep-two-1-m1/attempt-01", "sweep-two-1-m1", "M11"),
    (new / "historical-aborted/05-m2-target-b", "05-m2-target-b", "M12"),
]:
    provenance(parent, run, milestone)
    sources[-1]["id"] += "-aborted"
assert len(cpu) == 195
assert len({x["attempt"] for x in sources}) == 56
by_id = {x["run"]: x for x in cost}
for group, n in [("clean", 3), ("mixed", 3), ("noisy", 2)]:
    for key in ["offer_B", "all_B"]:
        reductions = [
            100 * (1 - by_id[f"{group}-{i}-m1"][key] / by_id[f"{group}-{i}-m0"][key])
            for i in range(1, n + 1)
        ]
        print(group, key, round(statistics.median(reductions), 2))
for model in ("m1", "m2"):
    cohort = [x for x in cost[-12:-6] if model in x["run"]]
    print(
        model,
        [
            round(statistics.median(x[k] for x in cohort), 3)
            for k in ("offer_B_per_sent", "work_B_per_stored", "all_B_per_unique")
        ],
    )
assert sum(bool(x["commit"]) for x in sources) == 23
assert all(
    x["commit"] and x["tree"] and x["image"] for x in sources if x["effective_sha256"]
)
assert {r["run"] for r in cpu} == set(by_id)
assert len([x for x in cost if x["work_B"]]) == 12
assert max(x["edge_before_B"] for x in cost if x["work_B"]) == 603
assert all(not x["edge_after_B"] for x in cost)
save("reconciliation", history)
save("provenance", sources)
save("cost", cost)
save("cpu", cpu)
