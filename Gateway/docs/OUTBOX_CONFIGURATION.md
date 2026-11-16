# Durable outbox configuration and operation

`config/common.toml` supplies the outbox settings for all three profiles:
`vm.toml`, `datn-server.toml`, and `pi.toml`. The existing replay SQLite path is
also the outbox path. There is no second database and no delivery-disable switch.
Use one processing instance per database file. `database.lock` uses a Linux
advisory lock; it is released by the kernel after process termination. Do not
remove or replace an active lock file.

| Section / parameter | Default | Meaning |
| --- | --- | --- |
| `outbox.max_pending_messages` | 10000 | Pending row count, including uncertain sends. |
| `outbox.max_pending_bytes` | 8388608 | UTF-8 bytes of serialized pending payloads; excludes SQL/index overhead. |
| `outbox.wal_max_bytes` | 4194304 | WAL pressure threshold, with reserved mutation headroom and checkpoint backpressure. |
| `outbox.min_free_bytes` | 16777216 | Filesystem free-space reserve before writes. |
| `outbox.retry_initial_seconds` | 1.0 | First failed/uncertain delivery delay. |
| `outbox.retry_max_seconds` | 16.0 | Maximum exponential retry delay. |
| `outbox.batch_size` | 10 | Maximum rows examined for a delivery slice; pacing usually sends one. |
| `outbox.max_per_second` | 10.0 | Maximum application publish/confirmation attempts per second. |
| `outbox.poll_interval_seconds` | 0.1 | Maximum ingress/health wait; delivery deadlines shorten it. |
| `storage.database_max_bytes` | 67108864 | SQLite main database page limit, shared by replay and outbox. |
| `storage.budget_bytes` | 268435456 | Existing total owned runtime file budget; violation fails the service explicitly. |
| `server_mqtt.publish_ack_timeout_seconds` | 10 | Maximum blocking wait on one publish attempt. |
| `replay.cache_ttl_seconds` | 600 | Replay retention; pending IDs remain protected beyond expiry. |

The loader rejects nonfinite, boolean and out-of-range outbox settings. Pending
count is limited to 1–100000, pending bytes to 1 KiB–32 MiB, WAL threshold to
2–16 MiB, free reserve to 0–1 GiB, batch size to 1–100, rate to 0.1–100/s,
polling to 0.01–1 s, initial retry to 0.1–300 s and maximum retry to
0.1–3600 s (at least the initial retry). Keep the existing ingress bounds and
32 MiB JSONL retention. Review budgets against the entire Pi filesystem.

Acceptance refuses a message with `OUTBOX_FULL` when pending count/bytes,
SQLite page capacity, WAL pressure or free-space reserve prevents insertion.
It leaves both replay and outbox unchanged for that refused message. Existing
accepted rows are never evicted. Capacity refusals aggregate in JSONL once per
second with exact counters. Fix capacity and resend a refused message with an
otherwise valid timestamp. Pending accepted messages need no Node retry.

**Ingress boundary:** the existing local MQTT subscription uses automatic ACK,
a clean session and a bounded RAM queue. A Node PUBACK acknowledges the local
broker. Neither that PUBACK nor the subscriber's automatic ACK proves the
Gateway committed an outbox row. Overflow and invalid input are explicitly
refused and counted, with no application ACK channel to tell the Node. Inputs
still in RAM, and messages published while the Gateway is unsubscribed, can be
lost. This milestone guarantees recovery after **durable Gateway acceptance**;
it does not add durable ingress. A Node needing confirmed acceptance requires a
future application receipt/retry protocol. Simply withholding MQTT ACK with the
current clean session would not provide that protocol.

PUBACK at the Server permits local outbox removal; it does not certify InfluxDB
storage. Use real database queries and monitor the existing Server durable inbox.
During an ambiguous timeout the sender holds one Paho publish object and stops
FIFO advancement. Paho may retransmit that QoS 1 packet after reconnect; it does
not accumulate a new RAM packet on each application retry. Following a process
restart the retained row is republished and downstream deduplication applies.
A slow/poisoned head blocks later rows until the fault is resolved.

Inspect the active DATN profile:

```bash
systemctl --user status simugw-processing
cat .local/logs/integration-gateway.summary.json
journalctl --user -u simugw-processing -n 20 --no-pager
```

Summary counters are process-lifetime values. `accepted` counts commits in this
process; `recovered_pending` records its startup backlog; `forwarded_confirmed`
counts rows cleared following PUBACK. `delivery_attempts` counts application
confirmation attempts, and `retry_attempts` counts attempts whose row already
has a persisted failure. They exclude Paho transport retransmissions and TCP/TLS
reconnects. A crash before recording a failure can leave an uncertain row with
zero failures. `forward_failed` counts failed attempts, so it is not a partition
of accepted messages. Normally, with one owner:

```text
accepted + recovered_pending = forwarded_confirmed + outbox.pending
received = accepted + sum(rejected_by_reason)
```

`forward_ratio` uses accepted plus recovered backlog as its denominator. Summary
files update at most once per second, and immediately on connection health
changes. Check `process_id` against the current service; a leftover summary alone
is not proof of readiness. An empty queue means broker acknowledgment cleanup,
not independent confirmation of Influx storage.

SQLite uses WAL, synchronous FULL, a 1 MiB page cache, 128-page automatic
checkpoints and a 512 KiB retained journal target. The journal target alone is not
a hard WAL cap. Before mutations, the owner reserves 1 MiB plus twice the payload
size and requests TRUNCATE checkpointing if necessary. A reader preventing that
checkpoint causes refusal/deferred cleanup rather than unbounded continued WAL
writes. Keep diagnostics read-only and short lived; never leave a read transaction
open. The pressure threshold is a guard with conservative per-mutation headroom,
not an SQLite/OS filesystem quota. The main database is separately page bounded.
An individual payload too large for the WAL reserve is refused. Migration is a
one-time additive transaction; back it up before applying it.

Do not lower a database limit below its existing page allocation: startup refuses
that condition without shrinking or replacing the database. Draining makes pages
reusable; it does not automatically shrink the main file. Do not vacuum a live
queue as a routine capacity response. Restore free space or adjust reviewed
limits instead of deleting replay state or pending rows.

Read [DURABLE_OUTBOX_REPORT.md](DURABLE_OUTBOX_REPORT.md) for executed results,
crash assumptions, microSD tradeoffs, safe rollback and physical deployment steps.
