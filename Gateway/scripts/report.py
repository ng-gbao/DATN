import json
import platform
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime,timezone
from pathlib import Path

path=Path(".local/reports/all-tests.xml")
root=ET.parse(path).getroot()
cases=root.findall(".//testcase")
def status(case):
    return "FAIL" if case.find("failure") is not None or case.find("error") is not None else "SKIP" if case.find("skipped") is not None else "PASS"
mapping={
1:["test_valid[AT01]"],2:["test_valid[AT02]"],3:["test_auth[AT03]"],4:["test_auth[AT04]"],
5:["test_AT05_publish_acl"],6:["test_AT06_subscribe_acl"],7:["test_rejected[AT07]"],
8:["test_auth[AT08]","test_AT08_topic"],9:["test_rejected[AT09]","test_AT09_strict_json"],
10:["test_rejected[AT10]","test_AT10_schema","test_AT10_missing_field"],
11:["test_rejected[AT11]"],12:["test_rejected[AT12]"],13:["test_rejected[AT13]"],14:["test_rejected[AT14]"],
15:["test_AT15_AT16_replay_restart"],16:["test_AT15_AT16_replay_restart","test_AT16_persistent_replay"],
17:["test_AT17_AT18_burst","test_AT17_fake_clock"],18:["test_AT17_AT18_burst","test_AT18_independent_quota"],
19:["test_AT19_AT20_tls","test_valid"],20:["test_AT19_AT20_tls"],21:["test_AT21_outage_recovery"],
22:["test_AT22_systemd"],23:["test_AT23_seed"],24:["test_AT24_stress"],25:["test_AT25_python_and_pip_check"]}
rows=[]
results=[]
for at,names in mapping.items():
    selected=[c for c in cases if any(c.attrib["name"].startswith(n) for n in names)]
    outcome="NOT RUN" if not all(any(c.attrib["name"].startswith(n) for c in selected) for n in names) else "FAIL" if any(status(c)=="FAIL" for c in selected) else "SKIP" if any(status(c)=="SKIP" for c in selected) else "PASS"
    results.append(dict(id=f"AT-{at:02}",status=outcome,tests=[c.attrib["name"] for c in selected]))
    rows.append(f"| AT-{at:02} | {outcome} | "+", ".join(sorted(set(c.attrib["name"].split("[")[0] for c in selected)))+" |")
versions=subprocess.check_output([".venv/bin/python","-m","pip","freeze"],text=True)
meta=dict(generated_at=datetime.now(timezone.utc).isoformat(),python=platform.python_version(),platform=platform.platform(),
          tests=len(cases),passed=sum(status(c)=="PASS" for c in cases),failed=sum(status(c)=="FAIL" for c in cases),skipped=sum(status(c)=="SKIP" for c in cases),acceptance=results)
Path(".local/reports/results.json").write_text(json.dumps(meta,indent=2))
Path(".local/reports/test-results.md").write_text(f"""# Executed test results

Generated {meta['generated_at']}. Python {meta['python']}; {meta['platform']}.
Command: `bash scripts/test.sh` (executes `python -m pytest -q`, real Mosquitto).
{meta['tests']} cases: {meta['passed']} PASS, {meta['failed']} FAIL, {meta['skipped']} SKIP.
Acceptance statuses derive from JUnit assertions; no planned tests count as PASS.

| Acceptance ID | Status | Executed evidence/test functions |
|---|---|---|
"""+ "\n".join(rows)+"""

Evidence: all-tests.xml, all-tests.log, services.log, pip-check.txt, seed-run.json,
stress-*.json/CSV and evidence/* (per-test gateway JSONL, summary, receiver payloads and process logs).
AT-22 covers user systemd start/stop/restart, **not a reboot**. Boot testing NOT RUN:
no agreed snapshot/rollback; user services start on user-manager activation, not guaranteed at boot without linger.
AT-24 measures the VM only; see performance.md.
Initial TLS failures and their diagnosis are retained in initial-*-failure.log and docs/IMPLEMENTATION_REPORT.md.

Dependencies (installed and exercised):

```
"""+versions+"\n```\n")
stress=[json.loads(p.read_text()) for p in sorted(Path(".local/reports").glob("stress-*.json"))]
Path(".local/reports/performance.md").write_text("""# VM performance

Two concurrent publishers, seed 100/101, 30 messages each at 2, 5, 30 messages/s per device.
QoS 1, TLS forwarding, same processing subprocess as acceptance tests.
Throughput includes publishing and final observation; latency is Gateway monotonic receive-to-PUBACK/rejection,
excluding broker/socket queue wait before the worker receives it. CPU is process user+system ticks / elapsed,
expressed as percent of one core. RSS is sampled from /proc every 50 ms; peaks between samples may be missed.
Brokers, publisher/receiver and OS CPU/RAM are excluded. Low-count functional stress run, not capacity certification.
VM results do not represent Raspberry Pi performance.

| rate/device | sent | accepted | rejected | confirmed | receive/s | forward/s | mean ms | p95 ms | CPU % | RSS KiB |
|---|---|---|---|---|---|---|---|---|---|---|
"""+ "\n".join(f"| {r['per_device_rate']} | {r['sent']} | {r['accepted']} | {r['rejected']} | {r['forwarded']} | {r['input_throughput']:.2f} | {r['forwarded_throughput']:.2f} | {r['latency_mean_ms']:.2f} | {r['latency_p95_ms']:.2f} | {r['cpu_percent_one_core']:.2f} | {r['peak_sampled_rss_kib']} |" for r in stress)+"\n")
print(json.dumps({k:v for k,v in meta.items() if k!="acceptance"}))
