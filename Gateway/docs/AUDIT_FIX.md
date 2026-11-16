# Targeted audit fixes and Raspberry Pi resource validation

Date: 2026-11-11. Environment: Ubuntu 26.04.1 VMware, x86_64, Linux 7.0.0-42,
Python 3.13.5 venv, system Python 3.14.4 preserved, Mosquitto 2.0.22,
Paho 2.2.0, jsonschema 4.26.0, systemd 259.

## Outcome and boundaries

F-01, F-02, F-03, F-06 and F-07 are implemented. The final clean regression run
passed **92/92 tests: all 50 original tests plus 42 new tests**, with no skips.
The original test files are byte-for-byte unchanged. No durable outbox, delivery
semantics change, architecture replacement or additional dependency was added.

**Verified on VMware:** processing, authentication/ACL, verified server TLS,
forwarding, replay/rate limits, readiness/reconnection, finite queue/log bounds
and storage failure handling. Resource measurements below are VM measurements.
**Simulated resource constraints:** isolated gateway processes use cgroup v2
MemoryHigh=96 MiB, MemoryMax=128 MiB and MemorySwapMax=0. The project local
broker has a separate runtime MemoryHigh=48 MiB / MemoryMax=64 MiB limit.
The Ubuntu VM, Codex and unrelated services were never placed under these caps.
**Not verified on Raspberry Pi:** native ARM dependencies, CPU throughput, total
512 MB OS/service headroom, installed Debian footprint on an 8 GB card, microSD
write latency/endurance, power loss and physical boot behavior.

All measured resource workloads passed within the provisional budgets. This
report does not certify physical deployment readiness.

## Checkpoint and preservation

This project has no Git repository. Before editing, a compressed archive of all
43 existing authored files was verified against SHA256 hashes, and runtime,
credentials, certificates, state, unit copies and previous evidence were backed
up. SQLite also received a consistent online backup. See
`.local/reports/audit-fix/checkpoint-path.txt`, the referenced checkpoint's
`authored.tar.gz`, `sha256.json` and `replay-consistent.sqlite3`.

Only project-owned services/configuration and user-level cgroup properties were
changed. No root operations, package changes, reboots, system Python changes,
network configuration changes or host/physical-device actions were needed.
Protected runtime files were compared with the checkpoint and remain unchanged;
replay state was never reset. Historical evidence was not deleted. Runtime broker
configs have an additional backup in `.local/history/broker-limits-*`.

## Findings resolved

| Finding | Implementation | Executed evidence |
|---|---|---|
| F-02 HIGH | Both config loading and the actual Forwarder path require boolean `true` TLS. Default CA-file trust must construct a validating context; empty/missing/invalid CA fails before MQTT. Explicit `tls_trust="system"` selects system roots. Hostname checking and CERT_REQUIRED remain enabled. | Missing CA and invalid booleans; secure system-context tests; wrong CA and wrong hostname through Forwarder, including synchronous SSLCertVerificationError; valid TLS forwarding and original AT-19/20. |
| F-03 HIGH | Both brokers: 8192-byte full packets, 4096-byte payloads, 1 MiB queued bytes/client, 1000 queued messages/client, 32 MiB heap and 32 connections. Callback rejects payloads >2048 bytes without queueing them. Application ingress charges payload + UTF-8 topic + 256 bytes/item against 1 MiB, with a separate 1000-item cap. Rejection metadata contains no stored payload. | Real valid 2048-byte forwarding; 2049-byte callback rejection; 4097-byte broker payload rejection; >8192-byte packet rejection; byte/count saturation and 10,000 controlled drops; original and new bursts. |
| F-01 MEDIUM | An instance-local stdlib-backed `date-time` checker requires extended UTC date/time, uppercase T/Z, seconds and optional decimal fractions, then validates calendar/time fields. No optional format extra is needed. Freshness/replay order is preserved. | 14 valid/invalid timestamp cases, including basic/week dates, offsets, bad calendar dates, missing seconds, commas, leap seconds and trailing newlines; original freshness/replay tests. |
| F-06 MEDIUM | Connection readiness requires matching successful SUBACK, with subscribe-return/SUBACK error handling. Disconnect/connect failure clears readiness. Summary exposes local/server connection/subscription status and ready/degraded health. `started` is emitted only when both paths are ready. Paho reconnect/backoff and resubscription remain active. | Failed/denied/unmatched SUBACK unit tests; start while local broker is unavailable; recovery and a second outage/recovery; fresh forwarding; current systemd invocation SUBACK/ready evidence plus fresh telemetry. |
| F-07 MEDIUM | JSONL rotates at 4 MiB, seven backups, at most 32 MiB total. Repeated rate/queue overloads aggregate at most once/second with exact counts. Storage errors propagate instead of being silently swallowed by logging. SQLite gets a 64 MiB page limit, 128-page WAL autocheckpoint and 1 MiB retained journal target; owned runtime files are checked against 256 MiB. | Scaled rotation/oldest-retention test; 1000-to-one overload aggregation with exact counters; real SQLite FULL in a tiny isolated DB; injected ENOSPC; explicit process STORAGE_ERROR on an isolated 1 KiB budget; sustained rotation. |

The broker payload cap intentionally exceeds the 2048-byte telemetry contract by
a small fixed allowance. It admits the 2049-byte regression probe for an explicit
application reason code, accommodates protocol/forwarded-metadata overhead and
bounds allocation before Paho's callback. Larger packets are stopped by Mosquitto.
Callback resource rejection precedes worker quota/schema checks; broker-denied
traffic is absent from gateway received counters. Queue drops now contribute to
received/rejected counters and appear separately in ingress diagnostics.

The timestamp change enforces the existing schema/SRS RFC3339 intent, without
relaxing the schema or freshness window. Unsupported leap seconds are rejected;
valid timestamp precision is interpreted using Python datetime precision.

Broker directive meanings were checked against the installed 2.0.22 example
configuration and the [official Mosquitto manual](https://mosquitto.org/man/mosquitto-conf-5.html).
Callback and TLS behavior were checked against installed Paho 2.2.0 and its
[official client reference](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html).
Retention uses Python's [RotatingFileHandler](https://docs.python.org/3.13/library/logging.handlers.html#rotatingfilehandler),
with errors propagated to the service manager.

## Modified files

Existing files modified:

- `src/gateway/config.py`, `mqtt.py`, `processing.py`, `__main__.py`.
- `config/common.toml`, `config/simugw-pi.service`.
- `scripts/provision.py`.
- `docs/DEPLOY_PI.md`.

New files:

- `src/gateway/ingress.py`, `src/gateway/eventlog.py`.
- `config/broker-limits.conf`.
- `scripts/apply-broker-limits.py`, `scripts/resource-check.py`, `scripts/resource-check.sh`.
- `tests/unit/test_audit_fixes.py`, `tests/integration/test_audit_brokers.py`.
- This report, `docs/AUDIT_FIX.md`.

Generated files, backups, test fixtures, raw samples, reports and source snapshots
are under ignored `.local/`. Runtime `.local/runtime/{local,server}.conf` now
contain the limits. Only project service runtime cgroup properties were applied;
the Pi unit includes the gateway limits for future installation. VM runtime
properties do not persist through reboot. No installed unit was overwritten.

## Test results and diagnostics

| Run | Result | Evidence in `.local/reports/audit-fix/` |
|---|---|---|
| Initial regression | 50 PASS | `baseline-tests.xml`, `baseline-console.log` |
| F-02 first unit run | 7 PASS / 1 FAIL | `f02-unit.xml`, `f02-unit.log` |
| F-02 corrected test | 8 PASS | `f02-unit-retest.xml` |
| F-01 plus existing unit tests | 48 PASS | `f01-unit.xml` |
| F-03 plus unit regression | 50 PASS | `f03-unit.xml` |
| F-06 plus unit regression | 52 PASS | `f06-unit.xml` |
| F-07/storage plus unit regression | 59 PASS | `f07-unit.xml` |
| First combined suite | Collection ERROR | `first-full-console.log`, `first-full-collection.xml` |
| Second combined suite | 84 PASS / 4 FAIL | `second-full-tests.xml`, `second-full-console.log` |
| Third combined suite | 87 PASS / 1 FAIL | `third-full-tests.xml`, `third-full-console.log` |
| Clean combined regression | 89 PASS, 0 FAIL, 0 SKIP; 62.10 s | `fourth-full-tests.xml`, `fourth-full-console.log` |
| Final logging guard unit tests | 62 PASS | `final-unit.xml` |
| Final complete regression | 92 PASS, 0 FAIL, 0 SKIP; 61.46 s | `final-full-tests.xml`, `final-full-console.log` |

The first new trust test incorrectly assumed system CA directory roots were
already loaded before a handshake. OpenSSL loads capath roots lazily; the test
was corrected to check available default paths and mandatory verification rather
than an eager certificate count. The collection error came from identically named
new test modules; the integration file was renamed. Regression failures then
identified a disconnect string overwriting Paho's CONNACK ReasonCode and a
summary delayed after callback rejection logging. The code now keeps connection
failure diagnostics separate and drains ingress rejections immediately before
publishing counters. Original tests/assertions were not weakened or deleted.

`regression-preservation.json` verifies every original JUnit test identity is
present and passes in the final 92-case run. `tested-source-sha256.json` and
`change-inventory.json` record file preservation. The existing generated
`.local/reports/test-results.md` maps all AT-01 through AT-25 to PASS;
`.local/reports/pip-check.txt` confirms dependency consistency. Its old reboot
boilerplate is historical reporting debt (audit F-10); physical reboot was not
part of this task. Existing VM reboot evidence remains in `docs/REBOOT_TEST.md`.

## RAM, traffic and performance comparison

Controlled comparison uses checkpoint application source versus the final source,
with the same bounded brokers, endpoints, mock clients, Python and cgroup limits.
Each case has two publishers for 15 seconds, plus 10 seconds idle. Sampling is
100 ms from /proc; RSS samples can miss brief peaks, so VmHWM and cgroup peaks
are also retained. CPU is gateway process user+system time as percent of one VM
core. Broker/OS/client CPU is excluded. Latency below is worker-to-PUBACK for
confirmed messages only, excluding ingress/socket wait; rejected traffic latency
remains in raw logs. This avoids comparing per-message rejections against the
new aggregated rejection records. Short runs have scheduling/storage-cache noise.

| Revision | msg/s/device | Sent/received | Accepted | Rejected | Confirmed | CPU % | Gateway peak RSS MiB | Confirmed latency mean / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Before | 2 | 60 | 60 | 0 | 60 | 0.67 | 32.76 | 2.77 / 6.56 |
| Before | 5 | 150 | 150 | 0 | 150 | 1.53 | 32.77 | 2.66 / 7.10 |
| Before | 30 | 900 | 168 | 732 | 168 | 5.20 | 32.97 | 2.20 / 3.77 |
| After | 2 | 60 | 60 | 0 | 60 | 0.80 | 33.22 | 2.49 / 4.24 |
| After | 5 | 150 | 150 | 0 | 150 | 1.53 | 33.38 | 2.00 / 2.87 |
| After | 30 | 900 | 168 | 732 | 168 | 6.80 | 34.15 | 2.36 / 3.79 |

Final normal-rate combined gateway/local-broker RSS peaks were
41.93 MiB (2/device/s) and
42.09 MiB (5/device/s); high-load combined
peak was 42.86 MiB (30/device/s). Local broker
RSS peaks in those cases were 8.71,
8.71 and 8.71 MiB.

All cases have zero forward failures, unique received IDs from the published ID
set, and received = accepted + rejected. The 2/5 rates have no rejects; the 30
rate rejects excess traffic with RATE_LIMIT_EXCEEDED. Functional identity/count
checks are PASS; throughput/cost on ARM is NOT RUN. Mandatory checks add modest
memory/CPU cost; this is not an across-the-board speed improvement.

The 660-second soak sent/received/accepted/confirmed **2640** messages,
with **0** rejects and zero forward failures.
Gateway peak RSS was **34.65 MiB**, local broker peak
**8.71 MiB**, and the highest simultaneous gateway + local
broker RSS **43.36 MiB**. The remote mock-server
broker is excluded from that production combination; its VM peak was
10.66 MiB. Soak CPU was 0.83% of one VM core.
Gateway RSS initial / busy end / after 10 seconds idle was
32.89 / 34.65 /
34.65 MiB. Retained SQLite/diagnostic caches do not
immediately return RSS to startup; observed growth stayed small and bounded.
Cgroup memory.peak was 19.88 MiB; its accounting includes
page cache and differs from RSS. Every recorded memory.events pressure/max/OOM
counter was zero. The queue drained, with no ingress drops or leftover temp files.

The long soak began before the final legacy-log startup and per-device overload
aggregation guards were added; its accepted-message processing path is unchanged.
The final revision repeated all three short rates and the complete regression
suite after those guards. Raw samples, per-case counters/IDs, cgroup properties,
DB sizes, initial/busy/idle memory and source paths are retained in
`.local/reports/audit-fix/resources-20261111T092613Z/` and `.local/reports/audit-fix/resources-final-20261111T093958Z/`.


## Storage measurements and projections

Runtime peak (logs + SQLite DB/WAL/SHM + summary/temp samples) in the soak was
**1.342 MiB**, below 256 MiB. Scaled soak logging deliberately uses
64 KiB files and seven backups (512 KiB), exercising repeated rotation safely;
production defaults remain 4 MiB × 8 = 32 MiB. The separate unit test verifies
rotation/oldest-retention, legacy oversize refusal without deleting evidence, and
configuration rejection above 32 MiB. New generated retention-test records may
expire by policy; pre-existing evidence is preserved in the checkpoint.

At the end, SQLite contained 2401 live replay IDs, 74 pages of
4096 bytes (0.289 MiB after shutdown checkpoint).
The 600-second retention at 4 messages/s predicts about 2400 live IDs. Last-minute
DB allocation was 299008–303104 bytes;
max live WAL was 547992 bytes.
No leftover `.tmp` files were found after idle. SQLite reuses expired pages rather
than shrinking the file automatically. At the configured 10 accepted messages/s
aggregate, expected steady replay occupancy is about 6000 IDs plus burst/cleanup
slack, not seven days of payloads. The independent 64 MiB database page cap and
256 MiB runtime guard remain in place.

Measured normal final JSONL generation was 419.4 bytes/accepted input
(two events). Applying that VM record size to continuous normal traffic gives:

| msg/s/device | Generated log MiB / 24h | Generated log MiB / 7d | Retained log ceiling after either interval |
|---|---:|---:|---:|
| 2 | 138.2 | 967.6 | 32 MiB |
| 5 | 345.6 | 2419.1 | 32 MiB |

These are linear generation estimates, not seven-day executed tests. Retention
holds logs to 32 MiB, with state bounded separately; 32 MiB logs + 64 MiB DB +
the normal ~1 MiB WAL/SHM/summary working allowance is approximately 97 MiB,
below 256 MiB. Live WAL can exceed that allowance; see the guard caveat below.
There is no accumulation of timestamped temp files in the application.

VM kernel /proc/write_bytes during the soak reported
53.27 MiB, approximately
6.81 GiB/day if sustained.
This write accounting is different from retained storage, can include filesystem
costs, and is **not** physical microSD write amplification, latency or endurance.
It is a material reason to validate real storage behavior and consider F-08
write-reduction work separately before unattended deployment.

The observed source/config/scripts plus VM venv footprint was approximately
19.44 MiB, excluding the interpreter/OS.
At report time all `.local/` artifacts, evidence, backups, caches and test runs
occupied 58.28 MiB of apparent file data, also below 256 MiB;
that development inventory is distinct from production runtime retention.
VM `.tools` binaries (37.54 MiB) and test/report/cache files are not Pi deployment
assets. See storage-inventory.json for the explicit categories. Available VM
disk space was inspected; it does not establish Debian's remaining space on the
8 GB target card.


Storage limits are operational controls, not a hard filesystem quota. The runtime
checks its log/state files after a changed summary; the atomic summary has one
bounded snapshot. A write can cross a threshold before detection. SQLite's journal_size_limit controls retained journal
size, not a strict maximum live WAL. A pinned external reader can delay
checkpoints; the 256 MiB guard then stops processing with STORAGE_ERROR. Do not
hold external read transactions open. Existing evidence, archives, test artifacts,
OS packages, broker/journald files and arbitrary files elsewhere are outside that
runtime guard and require their own retention/free-space policy.

ENOSPC was injected into the application log stream. SQLite's actual FULL error
was triggered using max_page_count on a tiny temporary database; replay entries
survived. A separate process exceeded a deliberately tiny isolated budget and
exited nonzero with STORAGE_ERROR without deleting state. No actual filesystem
was filled, no partition was changed, and no privileged quota was required.
The failure policy remains fail-stop/systemd restart; capacity/permission errors
need operator repair and can otherwise cause restart loops. A late logging or
storage failure may follow broker ACK/replay claim, so loss remains possible.

## Remaining risks and Raspberry Pi assessment

The five targeted findings are resolved in the VM. The application is suitable
for the next **controlled physical Pi validation**, subject to measured OS/storage
headroom and a reviewed ingress transport. It is **not certified for unattended
physical deployment by these VM tests**. Provisional budgets were not relaxed.

- A 512 MB Zero 2W must accommodate kernel, Debian userspace, Mosquitto, gateway,
  page cache and administration together. Separate 128/64 MiB cgroup caps leave a
  nominal 320 MiB before other uses; this is allocation planning, not a measurement
  or reservation of OS headroom. Native ARM peak RSS/throughput remain untested.
- The 8 GB card is total physical capacity, not an 8 GB application partition.
  Measure the actual Debian install and journal/package growth; preserve free
  space and validate the chosen card, native Python dependencies and shutdown.
- Accepted telemetry still logs two structured events and SQLite durably commits
  replay claims. Per-message summary writes and replay expiry scans remain the
  documented F-08 cost. Aggregation/rotation reduce retained space and overload
  logging, but do not establish microSD endurance or actual physical write volume.
- Audit F-04's physical ingress transport decision remains: loopback VM plaintext
  is not a policy for untrusted node networks. Native listener/TLS deployment and
  ESP32/Pi time synchronization require separate review.
- Volatile ingress, clean MQTT sessions, replay-first acceptance, ambiguous/late
  PUBACK, and no durable outbox remain MVP limitations (F-05). QoS 1 is not
  exactly-once, and server outages may permanently lose accepted measurements.
- Ready/degraded is application status; systemd active alone is insufficient.
  A saved summary can outlive its process. Correlate the current invocation,
  successful SUBACK and fresh forwarding. Recovery retains bounded backoff.
- Journald/broker retention and OS free space must be reviewed on the Pi. VM mock
  server and mock receiver are test tools; do not deploy their credentials,
  certificates, native VM binaries or unbounded receiver history on the Pi.
- The existing provisioning fresh-install/partial-retry issue (F-09) and historical
  report wording (F-10) were outside this targeted implementation.

## Reproduction and final service state

Run from the project root using the existing Python 3.13 venv:

```bash
# Existing protected runtime: do not run provision.py again.
.venv/bin/python scripts/apply-broker-limits.py
systemctl --user restart simugw-local simugw-server simugw-processing
bash scripts/test.sh
# Checkpoint source is preserved; the resource script owns the test lock and
# stops/restores only project processing while it runs bounded transient units.
bash scripts/resource-check.sh --baseline-source "$PWD/.local/reports/audit-fix/baseline-source/src"
systemctl --user is-enabled simugw-local simugw-server simugw-processing
systemctl --user is-active simugw-local simugw-server simugw-processing
```

The long resource command defaults to a 660-second soak; the three short rates
run for 15 seconds each per application revision, with 10 seconds idle after each
case. Its cgroup properties and raw samples are saved in timestamped evidence.
The scripts restore project services through an EXIT trap. Keep backups and
previous run directories when reproducing, and record their storage separately.

All three project services are **enabled and active/running**, with NRestarts=0
at the final check. The restored running gateway also passed a separate final
smoke: 2/2 fresh node messages reached the TLS receiver with QoS 1, retain=false
and ready status from the current invocation. See services-final.txt,
final-service-smoke.json, final-restored-service.log, current-service-invocation.log,
final-full-tests.xml and final-verification-console.log. No unresolved mandatory
test failures or VM resource blockers remain; physical Pi verification is NOT RUN.
