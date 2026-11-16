# Milestone 03 — Durable Gateway Outbox & Reliability

**Status: PASS for the requested VMware implementation and verification.** Executed
2026-11-15 18:47–19:10 UTC (2026-11-16 locally, Asia/Jakarta). Physical Pi execution,
microSD endurance and physical power-loss durability remain unverified.

The Gateway now has atomic durable acceptance and bounded, persistent forwarding.
The active profile remains `config/datn-server.toml`, Server TLS endpoint
`127.0.0.1:8884`; the original mock profile and TLS broker on 8883 remain usable.
No DATN-Server source/configuration, credentials or Docker volumes were modified.

## 1. Problem and inspected baseline

The Milestone 02 report at `../docs/INTEGRATION_REPORT.md` was read completely,
as were the SimuGW SRS including both annexes and AGENTS.md. Inspection covered
all processing modules, configuration merge/launcher, MQTT callbacks, replay
SQLite, bounded ingress, logging, systemd units, tests, deployment docs, Server
consumer/validation/inbox/Influx writer, Compose and Grafana query tests.

Before this change, `Processor.process` committed `Replay.claim` before invoking
`Forwarder`. A disconnect, timeout, log failure or process crash after that commit
could lose an accepted payload while blocking its UUID for 600 seconds. A Paho
in-memory queued packet could survive a connection reconnect, but not a process
restart. Reconnect alone did not recover messages accepted during an outage.

Fresh executed baseline:

| Check | Result |
| --- | --- |
| Gateway unit tests | **62 passed**, 0 failed, 0 skipped. |
| Existing live DATN verifier | **30 passed**, 20 new IDs / 118 Influx field rows, 26 Gateway rejections. |
| Grafana | Datasource healthy; **17/17** actual panel queries returned data. |
| Existing telemetry | 26 messages / 154 field rows before baseline traffic; retained. |
| Runtime | Python 3.13.5, SQLite 3.49.1, Paho 2.2.0, x86_64 Ubuntu VM. |
| Services | Both original mock brokers, processing and all four Server services healthy. |

Baseline unit evidence: `.local/reports/m03/baseline-unit.xml`. Baseline live
evidence: `.local/reports/milestone02-20261115T184753Z/` and
`.local/reports/m03/baseline-live.log`. This run genuinely exercised the working
Milestone 02 integration before code changes.

## 2. Safety and backups

Verified pre-change backup:
`.local/backups/milestone03-20261115T184752Z/` (protected directory).
It contains 61 source/configuration/test/documentation/runtime files, processing
unit/drop-in copies, service and Server status snapshots, SHA256 manifest and an
online SQLite backup. The backup's integrity check and replay-row equality passed;
all 61 copied hashes were verified. The then-current replay table had 20 rows.

Additional verified online SQLite snapshots were taken immediately before each
live outbox test, under `.local/backups/m03-pre-live-<UTC>/`. Historical snapshots
are evidence, **never routine rollback replacements for current state**. Normal
TTL expiry cleanup continues; migration itself preserves existing replay values.
Thirteen protected runtime/profile/ACL/launcher files still matched the initial
manifest at the final check. The active DATN drop-in, CA and credentials were kept.

No privilege escalation, host firewall/network changes, VM interruption, credential
regeneration, volume deletion, forced reset or destructive database reset occurred.
The legacy regression suite briefly stopped/restarted the existing local broker
for its pre-existing availability test, then restored it. The outbox outage tests
used a private TCP relay, leaving both broker services running. The existing
Milestone 02 verifier restarted only the DATN MQTT broker for its reconnect test.
Consumer, InfluxDB and Grafana were never stopped or recreated by this task.

## 3. Architecture

```mermaid
flowchart LR
  N[Mock nodes] --> L[Local MQTT broker]
  L --> I[Bounded RAM ingress]
  I --> V[Existing Edge Security]
  V --> T[One SQLite transaction: replay claim + outbox payload]
  T --> W[Paced FIFO worker]
  W --> M[MQTT 3.1.1 / QoS 1 / verified TLS]
  M --> B[DATN MQTT broker]
  B --> C[Existing durable consumer inbox / dedup]
  C --> D[InfluxDB]
  D --> G[Grafana]
  B -- PUBACK --> W
```

One application worker owns the replay/outbox SQLite connection. Paho network
threads only enqueue bounded ingress data or update connection/publish objects.
There is no extra database daemon, worker thread, dependency or unbounded Python
queue. A Linux `flock` on `<sqlite_path>.lock` prevents two application owners;
SQLite transactions provide atomicity. Read-only, short-lived diagnostic readers
and online backup are supported. Do not delete an active lock file.

Runtime calls `Processor(..., auto_forward=False)`: validation durably enqueues,
then the same event loop runs independent delivery slices even when no Node sends
again. The default synchronous Processor API remains useful for existing callers
and regression tests; production uses paced delivery.

## 4. Schema and transaction semantics

The existing file and replay table are retained:

```sql
CREATE TABLE replay (
    device TEXT, id TEXT, expires REAL,
    PRIMARY KEY(device,id)
);
CREATE INDEX replay_expiry ON replay(expires);
CREATE INDEX replay_case ON replay(device,id COLLATE NOCASE);
CREATE TABLE outbox (
    device TEXT NOT NULL,
    id TEXT NOT NULL,
    topic TEXT NOT NULL,
    payload TEXT NOT NULL,
    payload_bytes INTEGER NOT NULL,
    accepted_at REAL NOT NULL,
    failures INTEGER NOT NULL DEFAULT 0,
    next_attempt REAL NOT NULL DEFAULT 0,
    PRIMARY KEY(device,id)
);
```

Migration uses `BEGIN IMMEDIATE` and `CREATE ... IF NOT EXISTS` in one commit.
It does not drop, replace or normalize existing rows in place. A case-insensitive
lookup also protects legacy uppercase replay IDs without rewriting them. New
internal keys use lowercase UUIDs; the forwarded source representation is kept.
The database remains readable by the old implementation. Safe rollback requires
an empty outbox, as described below.

After the existing topic whitelist, quota, strict JSON/schema, identity/sensor and
timestamp checks, acceptance does the following:

1. Serialize the exact forwarded envelope once with `json.dumps(..., allow_nan=False)`.
2. Check bounded WAL/free-space write capacity.
3. Begin an IMMEDIATE transaction and check pending UUID and unexpired replay claim.
4. Check pending count and serialized payload bytes.
5. Expire at most 32 eligible replay rows; pending rows protect their claims.
6. Insert/update the replay claim and insert the outbox row in the **same transaction**.
7. Commit, then increment `accepted` and log `ACCEPTED`.

An insert/commit failure rolls back the replay mutation. SQLite FULL becomes an
explicit `OUTBOX_FULL` refusal; other storage faults fail the service visibly and
leave transaction recovery to SQLite. A crash after commit but before counters or
logging leaves a recoverable row, even if no ACCEPTED event was written.

The preserved six fields are exactly `gateway_id`, `device_id`, `message_id`,
`timestamp`, `processed_at`, `measurements`. The stored topic and serialized JSON
are sent directly; retries do not recompute `processed_at`, replace timestamps,
regenerate UUIDs, change readings or add delivery fields. Freshness validation
applies at initial acceptance; recovered rows bypass revalidation. Server
validation deliberately has no receipt-time freshness limit, so delayed source
timestamps are compatible. Live tests covered brief delays; long delays beyond
600 seconds were covered with a controlled unit clock, not a days-long live test.

## 5. Message lifecycle

| State | Durable representation / action |
| --- | --- |
| Unaccepted | No new replay claim or outbox row. Pre-acceptance RAM input can be lost. |
| PENDING | Committed outbox row plus replay claim. Counts against all queue limits. |
| IN_FLIGHT | Same durable row; one Paho `MQTTMessageInfo` retained in RAM. |
| Uncertain/failed | Same row; persisted failure count and next-attempt diagnostic timestamp. |
| Broker acknowledged | PUBACK observed; SQLite cleanup transaction deletes row. |
| Recovered | Every retained row is eligible again; no persisted in-flight flag can strand it. |

A separate persisted IN_FLIGHT flag is unnecessary: retained presence always
means delivery remains owed. It saves one durable write per successful message.
Only PUBACK followed by successful cleanup removes a row. Cleanup also refreshes
an already expired replay claim after a long outage; normal immediate deliveries
leave replay expiry unchanged to avoid needless table/index writes.

If PUBACK arrives and cleanup fails or the process dies, the row is retained and
may be published again. If cleanup committed before termination, the row is gone
and is not published again. Pending IDs remain replay protected indefinitely,
even after ordinary TTL expiry. A refused capacity message claims no ID.

## 6. MQTT acknowledgment boundaries and delivery assumptions

There are three different boundaries:

- A Node QoS 1 PUBACK means the **local broker** accepted its publication.
- The Gateway's existing local subscription automatically ACKs when its callback
  returns; that callback only puts data in bounded RAM. It uses a clean session.
- A Server PUBACK permits outbox cleanup and means **Server broker acceptance**.
  It is not an InfluxDB receipt.

The implemented guarantee starts at the atomic SQLite acceptance commit. Accepted
rows remain recoverable within the configured limits and are forwarded at least
once when connectivity and writable storage return. This assumes an intact local
filesystem, working SQLite/fsync/storage, exclusive application ownership, retained
state, valid credentials/ACL/topic and eventual Server availability. No end-to-end
exactly-once guarantee is made.

Capacity refusal is a documented failure policy, not MQTT ingress backpressure:
`OUTBOX_FULL` is logged/counted and no replay claim is committed, but the Node may
already have PUBACK. Likewise `INGRESS_QUEUE_FULL` drops input before acceptance.
There is no Node application receipt topic. Messages in RAM, while processing is
stopped/unsubscribed, or before the commit are outside this guarantee. Making
Node PUBACK prove Gateway acceptance requires a future application receipt/retry
protocol and/or a separately designed persistent manual-ACK ingress session.

The existing Server already supplies case-normalized `(device,message)` durable
inbox deduplication, manual consumer ACK after inbox commit, persistent MQTT
subscription, retryable Influx writes and deterministic line protocol. Influx
identity includes canonical UUID and source event time; the first accepted
payload wins. These mechanisms were inspected and exercised without Server
changes. Broker/session/consumer capacity and retention still matter between
Server PUBACK and downstream durable intake. Actual Influx queries, rather than
PUBACK counts, establish the live persistence results below.

## 7. Retry, recovery and scheduling

Paho retains existing reconnect backoff of 1–16 seconds. No application publish
attempt or failure-update write occurs when the connection is known offline.
A ready transition or process startup makes the pending head eligible immediately.
Failures/uncertainty use monotonic retry delays of 1, 2, 4, 8, 16, 16… seconds by
default. The persisted `next_attempt` is diagnostic; startup/reconnect intentionally
probes immediately instead of depending on a wall-clock deadline. Timestamp/replay
security still requires trusted clocks.

FIFO advancement stops at an uncertain head. Its Paho publish object is reused
across application timeouts and connection reconnects, including a disconnect
racing with `publish()` returning NO_CONN. There is at most one application-owned
uncertain packet, rather than another RAM packet per retry. On process restart
that RAM object is gone, and the exact retained row is republished.

Publish waiting is bounded by the configured ACK timeout. A delivery slice has a
finite batch limit and rate cap; normally it sends one row before yielding.
`Ingress.get` sleeps until input, the next retry/rate deadline or the configured
health interval. Idle drain calls do not query a queue head when the cached depth
is zero. Summary writes are coalesced to one second except connection changes.
A blocked synchronous ACK wait can still delay validation by up to the ACK timeout;
the bounded ingress queue contains that exposure without unlimited RAM growth.

## 8. Resource limits and microSD tradeoffs

| Limit | Default |
| --- | --- |
| Pending messages / serialized JSON bytes | **10000 / 8 MiB** |
| Shared main SQLite database | **64 MiB**, `max_page_count` |
| WAL pressure threshold | **4 MiB**, with conservative mutation headroom |
| Filesystem reserve | **16 MiB** |
| SQLite page cache / autocheckpoint / retained journal target | **1 MiB / 128 pages / 512 KiB** |
| Delivery batch / maximum application attempt rate | **10 / 10 per second** |
| Retry initial / maximum | **1 / 16 seconds** |
| Ingress RAM charge / count | **1 MiB / 1000** |
| JSONL retention / total owned runtime budget | **32 MiB / 256 MiB** |

Pending byte count excludes SQLite overhead; the independent page limit bounds
that overhead. Draining reuses pages without automatic VACUUM. No accepted row is
evicted by age, capacity, retry count or log rotation. Replay expiry cleanup is
bounded; pending rows are excluded. Failed attempts do not append another payload.

`journal_size_limit` alone does not cap WAL growth. Before a mutation, the owner
reserves 1 MiB plus twice the payload size and requests a TRUNCATE checkpoint if
needed. If a reader pins the WAL, new acceptance is refused and ACK cleanup is
deferred with `OUTBOX_STORAGE_PRESSURE`. Unit tests held a read transaction and
verified refusal before the configured threshold and no growth on further refusal,
then successful recovery after reader release. The reserve is conservative for
bounded telemetry transactions; this threshold is a pressure guard, not an OS
quota or an unconditional SQLite WAL size guarantee. Migration can write indexes
in one transaction and is backed up separately. Do not use unbounded external
writers or pin long diagnostic snapshots.

WAL plus `synchronous=FULL` favors crash recovery when the OS/storage honor sync.
Normal delivery needs an acceptance commit and an acknowledgment-cleanup commit;
failures add bounded retry-state commits. Compared with the old replay-only path,
this costs more writes. Retained replay expiry is not rewritten on every immediate
ACK, no in-flight commit is added, known-offline periods add no retry DB writes,
and summary coalescing reduces write traffic. These are durability/write-amplification
tradeoffs; changing to weaker synchronization has not been validated here.
Measured kernel write counters include SQLite, log, summary and filesystem effects;
they are not microSD physical write counts or endurance predictions. The Pi's
complete OS, Mosquitto, journal and other storage must also fit its 512 MB RAM and
microSD. No Pi performance or physical power-loss claim is supported by this VM.

## 9. Configuration and observability

The complete defaults, validated ranges and operation examples are in
[OUTBOX_CONFIGURATION.md](OUTBOX_CONFIGURATION.md). All profiles inherit them.
`config/pi.toml` already places replay/outbox at `/var/lib/simugw/replay.sqlite3`;
the VM/DATN profiles retain `.local/state/replay.sqlite3`. No credential or
endpoint change is needed for the feature. Both TLS certificate and hostname
verification remain enabled. MQTT stays 3.1.1, QoS 1, retain=false.

Counters are process lifetime, not durable totals. `recovered_pending` records
startup backlog. `retry_attempts` counts attempts after persisted failures;
Paho retransmissions and transport reconnects are separate. `forward_failed`
counts attempts, not a final rejected message. When storage is healthy:

```text
accepted + recovered_pending = forwarded_confirmed + outbox.pending
received = accepted + sum(rejected_by_reason)
```

`forward_ratio` uses the first equation's accepted-plus-backlog denominator.
`outbox` reports pending count/payload bytes and main/WAL/SHM file sizes.
`process_id` identifies the summary's owner; summaries can lag by one second or
outlive a process. `health.ready` describes both MQTT paths, not database storage
confirmation or unlimited queue capacity. Use queue/refusal/storage metrics too.

## 10. Added and modified files

| Files | Change |
| --- | --- |
| `src/gateway/outbox.py` (new) | Additive schema, atomic claim+enqueue, owner lock, capacity/WAL guards, durable cleanup. |
| `src/gateway/processing.py` | Existing validation preserved; enqueue/drain split, paced retries, recovery counters. |
| `src/gateway/mqtt.py` | Reuse one uncertain publish object; send stored bytes/topic, confirm PUBACK. |
| `src/gateway/__main__.py` | Independent drain, deadline-aware wait, coalesced summaries, process ID. |
| `src/gateway/config.py`, `config/common.toml` | Bounded validated outbox settings inherited by all profiles. |
| `src/gateway/eventlog.py` | Aggregate capacity refusals with exact counts. |
| `tests/unit/test_outbox.py` (new) | 23 executed migration/transaction/recovery/capacity/retry/config cases. |
| `tests/conftest.py` | Ignore summaries from an older process ID. |
| `tests/integration/test_acceptance.py` | Assert async queue drain; isolate outage connection; await current summary. |
| `tests/integration/test_audit_brokers.py` | Verify installed service using its actual selected profile/log path. |
| `tests/stress/test_stress.py` | Require all accepted rows to drain before final reconciliation. |
| `scripts/verify-durable-outbox.py` (new) | Bounded real Server tests, backup/restore, Influx/Grafana evidence, resource counters. |
| `scripts/outbox_test_support.py` (new) | Reusable private opaque TLS byte relay for tests. |
| `docs/OUTBOX_CONFIGURATION.md` (new), this report (new) | Full operational and technical documentation. |
| `README.md`, `docs/IMPLEMENTATION.md`, `docs/DEPLOY_PI.md`, `docs/SRS.md` | Current behavior, commands, delivery extension and hardware deployment delta. |

No dependency additions or Server changes. `vm.toml`, `pi.toml`,
`datn-server.toml`, launcher, installed units/drop-in, CA, credentials and ACL files
were preserved. Source is not a Git checkout; a review patch is retained in the
ignored evidence directory instead of claiming a commit was made.

## 11. Automated tests and debugging results

Executed commands from SimuGW:

```bash
PYTHONPATH=src PYTHONPYCACHEPREFIX="$PWD/.local/cache/python" \
  .venv/bin/python -m pytest -q tests/unit --tb=short \
  --basetemp=.local/test-runs/m03-outbox5 \
  --junitxml=.local/reports/m03/outbox-unit.xml
scripts/test.sh
PYTHONPATH=src PYTHONPYCACHEPREFIX="$PWD/.local/cache/python" \
  .venv/bin/python scripts/verify-durable-outbox.py
PYTHONPATH=src PYTHONPYCACHEPREFIX="$PWD/.local/cache/python" \
  .venv/bin/python scripts/verify-datn-integration.py
```

| Coverage | Final executed result |
| --- | --- |
| Existing + new unit suite | **85 passed** (62 existing + 23 new), no failures/skips. |
| Full regression | **115 passed**: 85 unit, 27 broker integration, 3 stress, no failures/skips; **79.60 s**. |
| Fresh final live outbox verifier | **11 PASS checks**, 43 accepted/stored unique IDs, final pending 0. |
| Final Milestone 02 live regression | **30 PASS checks**, 20 accepted/stored IDs, 26 Gateway rejections, 17 Grafana queries. |
| Rollback schema compatibility | PASS using old source against a current isolated DB copy with empty outbox; accept/replay/integrity checks passed. |

Unit coverage includes existing security, additive migration preserving old values
and uppercase keys, insert-trigger failure rolling back both writes, count/byte
refusal and recovery, actual SQLite page FULL, disk reserve refusal without DB
growth, pending replay after TTL, bounded exponential retry and FIFO pacing,
reconnect bypass, reuse of uncertain Paho SUCCESS/NO_CONN objects, exclusive owner,
SIGKILL before commit/after commit/after PUBACK-before-cleanup, pinned-reader WAL
pressure/recovery, and invalid configuration bounds.

Early new-test runs exposed deterministic fixture UUID reuse, an oversized byte
threshold, and an insufficient WAL-filling test iteration bound. Fixtures were
corrected with unique IDs and explicit boundary values. The first full run was
**110 passed / 5 failed**: asynchronous delivery/coalesced summaries broke old
immediate assertions; restarting the mock broker also raced a clean-session
observer subscription. Tests now wait for all expected delivery and isolate only
the test stream. Deadline-aware waits corrected unnecessary delivery delay.
No security expectations were removed or weakened. Both failed and passing full
run evidence are retained in `.local/reports/m03/first-full-suite.*` and
`final-full-suite.*` respectively.

## 12. Live end-to-end evidence and results

Final outbox evidence:
**`.local/reports/milestone03-20261115T190226Z/`**.
Final original-verifier evidence:
**`.local/reports/milestone02-20261115T190305Z/`**.
The first successful outbox run at `milestone03-20261115T185448Z/` and intermediate
post-change regression at `milestone02-20261115T185542Z/` are retained too.

The final outbox run paused the installed processor, made a verified production DB
backup and launched a controlled Gateway child with isolated SQLite/log/profile.
It used the real local broker and real DATN TLS/consumer/Influx/Grafana, with a
private loopback TCP relay preserving end-to-end certificate validation. It
restored the installed DATN processing service in `finally`.

| Scenario | Actual result |
| --- | --- |
| Normal full BME280/ENS160 data | 20 accepted, 20 PUBACK-cleaned, 20 unique Influx points; one MQTT copy each. |
| Offline valid traffic | 12 new accepts durably queued; no publish attempt while known offline. |
| Graceful process restart | Exact 12 payloads survived; 4 additional accepts made depth 16. |
| Controlled SIGKILL while offline | All 16 rows and exact serialized payloads survived restart. |
| Reconnect without Node resend | All 16 automatically forwarded and stored; pending returned to 0. |
| Lost PUBACK | Relay discarded Server-to-Gateway TLS responses after establishment. Influx already contained the point while its outbox row remained pending; 2 bounded timeout observations. |
| SIGKILL after uncertain delivery | Same payload republished once after restart; 2 observed MQTT copies, **one** Influx point. |
| Capacity 4, send 6 | 4 accepts, 2 `OUTBOX_FULL`; refused IDs absent from replay, no eviction. |
| Capacity returned | Queue drained; both refused IDs accepted on retry and stored. |
| Lowercase / uppercase replay | 2 `REPLAY_DETECTED`; no new logical acceptance. |
| Final exact contract / storage | **43 unique messages / 258 field rows**, 44 observed MQTT copies, all metadata/readings/source times retained. |
| Existing telemetry | All **656** field rows present before this run unchanged afterwards. |
| Consumer | Delivered **154**, pending **0**, quarantine **0**, no validation rejections or write retries. |
| Grafana | Datasource OK; **17/17** dashboard panel queries returned data. |

The final original verifier then checked malformed/duplicate-key/nonfinite JSON,
identity mismatch, types/ranges/missing/extra fields, wrong sensor, oversize input,
stale/future timestamps, burst/independent rate limits, replay across restart,
TLS negative tests, authentication, ACLs and case-insensitive Server deduplication.
It stored 20 new unique IDs / 118 field rows; 26 Gateway rejections and 26 unique
IDs expected entirely absent from Influx were verified absent. Source fields and
broker QoS/retain flags were checked for every accepted message. All 914 existing
field rows were retained. Consumer delivered count reached **174**, with pending
and quarantine 0. Combined final telemetry is **174 messages / 1032 field rows**.
These totals include earlier retained telemetry and bounded test traffic, not
only Milestone 03's 43-message final recovery run.

Evidence includes source messages, actual MQTT capture, persisted offline payloads,
Gateway events, profile/process log, per-check results, actual Influx rows, Grafana
query responses and consumer snapshots. Final health/preservation/secret-scan
results are in `.local/reports/m03/final-state.json`; a fresh online DB snapshot
is `.local/backups/m03-final-20261115T191009Z/replay.sqlite3` (integrity and row
equality verified). All four Server container IDs still match the initial
baseline, Server Git status is clean, and all three Gateway services are active.
The final scan found zero secret matches across 56 text evidence files. A final
actual Influx query verified 174 messages / 1032 field rows and all 154 original
field rows unchanged (`final-influx-preservation.json`). Event times and decoded
Gateway/device tags were separately checked against all 258 actual final-outbox
field rows (`retained-event-metadata-verification.json`). The source-only review
patch is `.local/reports/m03/changes.patch`.

## 13. Quantitative VMware measurements

Final outbox run, defaults except ACK wait 0.7 s, connect wait 0.3 s and temporary
pending capacities 32 then 4. Payloads were full three-field sensor samples.
Normal/offline publications alternated devices at 0.12-second intervals.
CPU is delta process CPU time / wall interval, expressed as percent of one core.
RSS below is a phase-end observation, not a continuous peak. Recovery duration
includes transport reconnect delay; measurement windows also include observation
and database-query time. These are small functional workloads, not a saturation
benchmark or physical Pi measurements.

| Phase | New accepts / clears | Pending at phase end | Wall interval | CPU % | RSS KiB | Kernel write bytes | Write syscall bytes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Normal | 20 / 20 | 0 | 3.369 s | 1.484 | 34488 | 876544 | 704915 |
| Offline enqueue | 12 / 0 | 12 | 2.557 s | 1.173 | 34504 | 364544 | 314098 |
| Reconnect recovery | 0 / 16 recovered | 0 | 4.953 s | 0.606 | 34220 | 225280 | 152162 |

Observed SQL queue-drain time for the 16-row recovery was **4.243 s** from relay
restoration; the longer 4.953-second observation includes fresh summary/Influx
confirmation. Maximum exercised depth was **16**. The 12-message offline payload
sum was **3162 bytes**. Main DB was 28672 bytes during normal/offline phases and
36864 during recovery; retained WAL **524288 bytes**, SHM **32768 bytes**. Final
live DB after close was 36864 bytes. Known-offline delivery attempts/retries were
zero; the ambiguous case recorded two timeouts and a subsequent retry after crash.
No unbounded workload was run.

Bounded mock-broker stress results, 30 messages per device at each rate:

| Input rate per device | Sent / accepted / rate rejected / forwarded | Duration incl. drain | Forwarded/s | CPU % | Sampled peak RSS KiB |
| --- | --- | --- | --- | --- | --- |
| 2/s | 60 / 60 / 0 / 60 | 15.016 s | 3.996 | 0.932 | 34548 |
| 5/s | 60 / 60 / 0 / 60 | 6.030 s | 9.950 | 2.156 | 34524 |
| 30/s | 60 / 28 / 32 / 28 | 2.953 s | 9.482 | 2.371 | 34508 |

Raw measurements are `.local/reports/stress-{2,5,30}.{json,csv}`. All accepted IDs
were drained and reconciled with receiver counts. The stress script's terminal
`latency_ms` samples now measure delivery-attempt duration or rejection handling,
not total time spent waiting in the outbox; do not interpret them as queue latency.
Linux `/proc/<pid>/io` `write_bytes` and `wchar` were available; fsync counts,
physical device writes, endurance and power consumption were not measured.

## 14. Safe rollback and reactivation

The additive schema does not require database rollback. The old processor can
open the current file, but it does not drain pending outbox rows. Therefore pause
publishers, leave new code running until the queue drains, **stop the owner and
verify the actual database is empty before restoring old code**. Do not rely on a
possibly stale summary. Never restore the historical replay snapshot, remove the
outbox table, or delete pending rows. The compatibility rehearsal used an isolated
copy of current state and old source, leaving the production DB untouched:
`.local/reports/m03/rollback-compatibility/result.json`.

Exact commands to restore Milestone 02 behavior while keeping the active DATN
endpoint and all newer replay claims, from this VM, with publishers paused:

```bash
cd /home/shazy/DATN_VMware/SimuGW
# Let the current service drain while Server/storage are available.
cat .local/logs/integration-gateway.summary.json
systemctl --user stop simugw-processing
# Run this block as one command; a pending row aborts BEFORE any source restore.
.venv/bin/python - <<'PY'
import hashlib, json, shutil, sqlite3
from datetime import datetime, timezone
from pathlib import Path
root = Path.cwd()
old = root / '.local/backups/milestone03-20261115T184752Z'
files = ['src/gateway/processing.py', 'src/gateway/mqtt.py',
         'src/gateway/config.py', 'src/gateway/__main__.py',
         'src/gateway/eventlog.py', 'config/common.toml']
manifest = json.loads((old / 'manifest.json').read_text())
for name in files:
    assert hashlib.sha256((old/'files'/name).read_bytes()).hexdigest() == manifest[name]
with sqlite3.connect(root/'.local/state/replay.sqlite3') as db:
    assert db.execute('PRAGMA integrity_check').fetchone() == ('ok',)
    if db.execute('SELECT count(*) FROM outbox').fetchone()[0]:
        raise SystemExit('PENDING ROWS: state preserved; do not restore old code. Restart new code after fixing capacity/connectivity.')
    latest = root/'.local/backups'/('m03-code-rollback-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    latest.mkdir(parents=True, mode=0o700)
    with sqlite3.connect(latest/'current-state.sqlite3') as copy:
        db.backup(copy)
        assert copy.execute('PRAGMA integrity_check').fetchone() == ('ok',)
    for name in files:
        dest = latest/'current-code'/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root/name, dest)
    try:
        for name in files:
            shutil.copy2(old/'files'/name, root/name)
    except BaseException:
        for name in files:
            shutil.copy2(latest/'current-code'/name, root/name)
        raise
    (root/'.local/backups/m03-last-code-rollback.txt').write_text(str(latest)+'\n')
    print('Old source restored; CURRENT database retained. New code archived at', latest)
PY
# Execute only if the Python block succeeded:
systemctl --user start simugw-processing
systemctl --user is-active simugw-local simugw-server simugw-processing
journalctl --user -u simugw-processing -n 10 --no-pager
```

`outbox.py` can remain on disk unused by the old Processor; the empty outbox table
and additive indexes also remain. The old version resumes its documented
Milestone 02 outage limitations. Do not switch the endpoint to the mock broker
while a DATN backlog remains, because PUBACK at that destination would clear rows
intended for DATN.

If the guard fails, **keep state and new code intact**. The service is deliberately
stopped. Restart the new version with `systemctl --user start simugw-processing`
after fixing connectivity/capacity, drain, then repeat the guarded procedure. If
the new version cannot run safely, freeze it, retain a verified latest online
SQLite backup plus all source/configuration, and repair/drain with the new format.
An immediate resumption of the old processor with pending rows is not a safe
rollback. This is an operational drain prerequisite, not an irreversible schema
migration; no requested data need be discarded.

To reactivate the archived new code after the successful rollback above:

```bash
cd /home/shazy/DATN_VMware/SimuGW
systemctl --user stop simugw-processing
.venv/bin/python - <<'PY'
import shutil
from pathlib import Path
archive = Path('.local/backups/m03-last-code-rollback.txt').read_text().strip()
for name in ['src/gateway/processing.py', 'src/gateway/mqtt.py',
             'src/gateway/config.py', 'src/gateway/__main__.py',
             'src/gateway/eventlog.py', 'config/common.toml']:
    shutil.copy2(Path(archive)/'current-code'/name, name)
PY
systemctl --user start simugw-processing
cat .local/logs/integration-gateway.summary.json
```

For an endpoint-only rollback, use the Milestone 02 report's drop-in procedure
after draining first; retain the durable source and database. No code rollback
was applied to the live service during this task; the new implementation remains
active. The old-code compatibility rehearsal was executed on a copy.

## 15. Remaining limitations and Pi Zero 2W next steps

Verified here: resource bounds and failure policies, atomic acceptance, process
crash recovery, reconnect, bounded retries, Edge Security, MQTT TLS/ACL and actual
Influx/Grafana results on VMware. Remaining limitations are the documented
pre-acceptance ingress gap, broker-versus-storage acknowledgment gap, FIFO head
blocking, process-local counters, and reliance on correct local storage/clock/
credentials and eventual capacity. Outages beyond finite capacity refuse new data;
this is not unlimited buffering. No application receipt, external delivery ACK,
remote reconciliation or exactly-once protocol was added.

For physical deployment:

1. Back up the Pi image/config/state; inventory Debian ARM64, Python/SQLite,
   free disk, RAM, clocks, service ownership and active broker ports.
2. Copy source/config/locked requirements to `/opt/simugw`; build a native Python
   3.13 venv. Do not copy VM `.venv`, `.tools`, caches, evidence or test secrets.
3. Install a distinct least-privilege Gateway identity/credentials and Server public
   CA, with protected environment file. Set the real reachable Server DNS/IP and
   matching certificate SAN; keep TLS hostname verification enabled.
4. Preserve the existing Pi replay DB at `/var/lib/simugw/replay.sqlite3`, make a
   verified online backup and deploy common outbox settings. Use the reviewed
   `config/simugw-pi.service` StateDirectory/LogsDirectory, 96/128 MiB memory limits
   and no swap. Do not overwrite unrelated broker/network settings.
5. Synchronize Pi and Node clocks; run unit tests on the installed Python/SQLite
   and bounded BME280/ENS160/TLS/security/outage/restart/SIGKILL/capacity smoke
   tests, checking actual Influx UUIDs and Grafana panel queries.
6. Measure total RAM/cgroup use, CPU, queue recovery, main/WAL growth and actual
   storage-write behavior on Pi/microSD at expected and bounded overload rates;
   tune queue/rate/reserve budgets from those results. VM numbers are not sizing
   guarantees for the 512 MB board.
7. Validate Wi-Fi AP/STA, real ESP32 behavior, boot/service recovery, certificate
   renewal and clock recovery. Conduct a separately controlled physical power-loss
   test only on backed-up hardware; establish backup/endurance and outage capacity
   procedures before unattended deployment.

Technical references checked against the installed implementation:
[Paho client acknowledgment/reconnect behavior](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html),
[SQLite synchronization/resource pragmas](https://www.sqlite.org/pragma.html), and
[SQLite WAL/checkpoint behavior](https://www.sqlite.org/wal.html). These describe
software semantics; they do not establish physical power-loss durability in this VM.
