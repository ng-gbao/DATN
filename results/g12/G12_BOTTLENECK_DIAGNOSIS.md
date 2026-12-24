# G12 — Focused M1 bottleneck diagnosis

**G12 PASS.** The dominant M1 throughput bottleneck at two devices and 5 msg/s/device is the serial forwarding cadence. The Gateway waits for MQTT QoS 1 PUBACK, then arms a fresh 100 ms pacing interval. At saturation, that makes the actual cycle longer than 100 ms. Synchronous PUBACK waits on the shared admission worker are also the dominant measured contributor to ingress queue residence. The two effects account for distinct observed delays.

The historical M11 evidence is preserved. In its amended comparable two-device M0/M1 pair, ingress p95 was 6.4/158.4 ms and commit-to-first-send p95 was 20.21/42.10 s. The new controlled diagnosis reproduces the direction of the M1 backlog under shorter windows and isolates the effect of pacing using a stricter forwarding limit. The historical G10 FAIL remains in force, and the separate G10 replay PASS does not establish original delivery.

## Actual execution path

Pinned source commit `aac682a938754192555fa98529134c3acde5d1a5` and tree `acdb35d693632a59a301fe886b4d1654da17b085`.

1. `Gateway/src/gateway/__main__.py:48–63` receives authenticated MQTT traffic through the callback and queues a bounded ingress item. The callback can continue enqueuing while the main worker is occupied. The single worker at lines 70–94 dequeues at most one item per loop, processes it, invokes `drain()`, flushes logs/traces and updates health.
2. `processing.py:61–107` calls `SourceValidation.decide()` (`source_validation.py:69–140`). The worker checks the per-device bucket (5/s, burst 10), QoS/non-retained policy, payload, JSON, schema, sensor constraints, UUID, device identity and freshness, then constructs canonical forwarded telemetry.
3. `outbox.py:47,90–118` uses SQLite WAL with FULL synchronous durability, `BEGIN IMMEDIATE`, replay and pending checks, bounded expiry, replay claim and outbox insertion atomically. ACCEPTED is emitted after this transaction succeeds. The worker retains a single database owner.
4. `delivery.py:10–61` checks readiness, retry deadline and `next_send`; it selects the FIFO head and invokes `Forwarder.publish_stored()`. In `mqtt.py:96–102,124–147`, Paho publishes one QoS 1 non-retained item, retaining the message-info object across uncertain outcomes and synchronously waiting for PUBACK. The main Gateway worker cannot validate or commit the next ingress item during that call.
5. At `delivery.py:61`, `next_send = clock() + 1 / max_per_second` is evaluated after publish confirmation returns, before cleanup. The 100 ms delay therefore follows the ACK wait. `outbox.py:124–137` commits deletion of the confirmed head and occurrence trace and preserves the replay claim. Failure retains the durable head with retry backoff. The next loop can admit ingress during the pacing interval. `batch_size=10` cannot make this paced loop send faster because it checks the next deadline on each iteration.

Broker PUBACK is distinct from Consumer persistence. The Server receives, commits Inbox, writes typed InfluxDB and commits Inbox delivery in separately reconciled steps.

## Controlled diagnostic design

All workloads used the frozen M1 binaries and same two-device fixture family, seed, credentials mechanism, TLS and ACLs, validation, per-device rate quota, freshness, replay protection, SQLite FULL/WAL durability and M11 production/physical guards. Every run had a fresh isolated Compose project, CA, Gateway SQLite, Inbox and typed InfluxDB state. Each comprised 5 s idle, 15 s warm-up, 60 s offer and a maximum 300 s drain. Warm-up is included in the reliability accounting and excluded from the 60 s performance window. Low load uses 1/s/device. Both target experiments use 5/s/device. The only diagnostic perturbation is an isolated `[outbox] max_per_second = 8` override in the third run, which tightens the existing 10/s cap without changing application code or other policy. All three runs completed once with no experiment retries.

## Performance measurements

Trace intervals use the Pi monotonic clock. Stage values are per-run p95 in milliseconds. Commit-to-first-send includes the entire offered cohort through drain. Other M11 stage percentiles use the original offer-window timing selection. Sampled peak outbox counts are lower bounds on instantaneous peaks. Fixed-window confirmation throughput includes warm-up remnants during offer, whereas the offer-cohort Influx rate counts only offered UUIDs written during offer. The latter explains the difference between historical 8.33/s all-window storage and 7.82/s offer-cohort storage.

| Metric | Low 2/s | Target 10/s | Target 10/s, cap 8/s | Historical M1 10/s |
|---|---:|---:|---:|---:|
| Offered / ultimately stored | 120/120 | 600/600 | 600/600 | 1800/1800 |
| Ingress residence p95 (ms) | 0.82 | 66.32 | 46.23 | 158.42 |
| Validation p95 (ms) | 9.69 | 8.65 | 9.33 | 8.49 |
| Outbox commit p95 (ms) | 5.07 | 4.72 | 5.17 | 4.78 |
| PUBACK wait p95 (ms) | 17.39 | 46.15 | 36.40 | 40.80 |
| Cleanup p95 (ms) | 1.50 | 1.53 | 1.56 | 1.62 |
| Commit→first send p95 (s) | 0.00147 | 14.88 | 29.45 | 42.10 |
| Server commit p95 (ms) | 2.55 | 2.77 | 2.20 | 3.71 |
| Influx write p95 (ms) | 5.93 | 7.89 | 5.72 | 9.55 |
| Forward confirmations/s during offer | 2.00 | 8.45 | 7.03 | 8.34 |
| Offer-cohort Influx writes/s during offer | 2.00 | 7.97 | 6.27 | 7.82 |
| Sampled outbox peak | 0 | 121 | 222 | 391 |
| Ingress peak slots | 1 | 5 | 4 | 17 |
| Pi CPU seconds (sampled aggregate) | 2.56 | 9.62 | 9.22 | 30.18 |
| Ubuntu CPU seconds (sampled aggregate) | 0.72 | 2.66 | 2.09 | 13.12 |
| Pi cgroup peak MiB | 23.45 | 26.51 | 26.17 | 35.69 |

Historical offer duration was 180 s. New offer duration was 60 s. CPU values use per-process sampled deltas over each corresponding offer, and may omit the unsampled edges. Memory is the experimental cgroup peak over each full run. No quota rejection occurred in these four M1 rows. None of the resource observations establishes hardware saturation.

### Worker occupancy and queue overlap

| Offer-window traced interval (s) | Low | Target | Cap 8/s | Historical |
|---|---:|---:|---:|---:|
| Admission (dequeue→decision) | 1.05 | 4.41 | 4.62 | 14.02 |
| Validation, within admission | 0.53 | 2.22 | 2.32 | 7.00 |
| Durable acceptance transaction, within admission | 0.42 | 1.79 | 1.88 | 5.74 |
| Forward work (attempt→cleanup) | 1.85 | 9.25 | 7.04 | 29.86 |
| PUBACK wait, within forward work | 1.70 | 8.68 | 6.55 | 28.08 |
| Cleanup, within forward work | 0.15 | 0.57 | 0.49 | 1.77 |
| Admission + forward work / offer | 4.83% | 22.77% | 19.44% | 24.38% |
| Queue waits overlapping forwarding | 0/120 | 97/600 | 64/600 | 305/1800 |
| Share of summed queue residence overlapping forwarding | 0% | 85.8% | 85.1% | 88.5% |

Intervals are clipped to the offered window for occupancy. Admission and forwarding are disjoint on the single worker. Nested components must not be added again. These instrumented spans are a lower bound on busy wall time, excluding untraced loop bookkeeping, log flushing and other work. Queue overlap sums per-message residence, so simultaneous queue waits can count the same worker interval several times. At target, 5.974 s of the 7.096 s summed queue residence overlaps the PUBACK interval alone (84.2%); another 0.113 s overlaps cleanup. Source execution establishes why admission cannot proceed in that interval. At low load no ingress wait overlapped forwarding. Tightening pacing produces fewer forwarding opportunities, lower ingress p95 and less summed queue residence, while the durable backlog nearly doubles. This separates ingress blocking from durable service cadence.

### Backlogged service cycles and causality

Select consecutive first-send attempts wholly within offer for which the next FIFO entry was already durably committed when the previous PUBACK returned. For these pairs, source-level pacing predicts `send-to-send = PUBACK wait + configured gap + residual`. Residual includes cleanup and other scheduling work beyond the configured gap; cleanup often fits inside the gap. Means are computed on the same matched cycles. Percentiles of different stages are not additive.

| Backlogged cycle | Target cap 10/s | Diagnostic cap 8/s | Historical cap 10/s |
|---|---:|---:|---:|
| Matched cycles | 506 | 422 | 1500 |
| Configured gap (ms) | 100.00 | 125.00 | 100.00 |
| Mean PUBACK wait (ms) | 17.13 | 15.52 | 18.72 |
| Mean residual (ms) | 1.20 | 1.48 | 1.21 |
| Mean send-to-send (ms) | 118.33 | 142.00 | 119.93 |
| Predicted cycle throughput (1/mean), msg/s | 8.45 | 7.04 | 8.34 |
| Observed confirmations during offer, msg/s | 8.45 | 7.03 | 8.34 |
| ACK→next send p50 (ms) | 100.83 | 125.88 | 100.87 |
| ACK→next send p95 (ms) | 103.15 | 131.89 | 103.48 |

The configured post-ACK interval occupies 84.5% of the target backlogged mean cycle. The wait occupies 14.5%, and remaining delay about 1%. The observed 25.05 ms shift in median ACK-to-next-send closely follows the 25 ms controlled increase in pacing interval. Using target ACK and residual means unchanged, changing just the interval predicts 6.98/s; the measured 7.04/s cycle rate is close, with the measured ACK mean 1.62 ms shorter. Backlog peak rises from 121 to 222 and commit-to-send p95 rises from 14.88 to 29.45 s. The controlled configuration intervention and the measured cycle decomposition establish pacing as the dominant service-rate bottleneck, while synchronous ACK waits explain most observed ingress residence. The historical trace agrees independently.

## Reliability and production coexistence

| Run | Source attempts (warm + offer) | PUBACK | Durable accepted commits | Forward confirmations | Consumer commits | Inbox delivered | Typed InfluxDB | Gateway/Inbox pending |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Low | 150 | 150 | 150 | 150 | 150 | 150 | 150 | 0/0 |
| Target | 750 | 750 | 750 | 750 | 750 | 750 | 750 | 0/0 |
| Pacing diagnostic | 750 | 750 | 750 | 750 | 750 | 750 | 750 | 0/0 |

Independent UUID reconciliation cross-checked original publish digests, source PUBACKs, Gateway receive/commit/forward/cleanup, uplink digests, Consumer commits, Inbox delivery, actual saved SQLite databases, Inbox content and typed InfluxDB fields/time/tags. All 1,650 accepted messages reconciled, with no missing, duplicate or mismatched records. All three original M11 run verifiers also passed. Drain settled in 12.19/17.75/32.32 seconds, respectively. Both traces and all packet captures had zero recorded losses. The three experiments stopped their own isolated services and preserved stopped containers and database evidence.

Preflight confirmed bidirectional Ubuntu/Pi LAN reachability, pinned authenticated SSH, ESP32-C3 on the Pi AP at <LAN-address>, serial enumeration without opening/resetting `/dev/ttyUSB0`, healthy production services, clocks, disk/inode and memory reserves, and no conflicting running experiment. Six fresh physical source records were reconciled end to end before execution. Pi power saving remained off. Across the three runs 311 Pi samples were ready with zero production Gateway pending, 307/311 WLAN probes succeeded with isolated misses below the unchanged five-consecutive-miss guard. Minimum Pi available memory was 227,592 KiB and maximum temperature 41.86°C. All 78 Ubuntu production guard observations were healthy, maximum interval 5.24 s. Postflight passed with six more physical records reconciled through typed InfluxDB and both pending counts zero. The boot, service invocation/PID and production container IDs/start times/restarts matched preflight. Production services were healthy and isolated listeners were released. The final postflight status is recorded in the machine-readable result.

## Remaining uncertainty and disposition

The experiments isolate the scheduling contribution with a controlled cap decrease and establish the actual blocking path. They do not quantify the effect of improving the implementation, nor attribute PUBACK variability to one physical cause. WLAN, broker scheduling and TCP/Paho behavior can contribute to ACK latency. SQLite timings include journaling and storage but remain similar across the runs. No independent SD-card, CPU, memory or network saturation experiment was performed. Each configuration was measured once in this bounded campaign. The historical longer run supports the result but is unsuitable for direct tail equivalence with the shorter window.

The simplest justified M2 candidate is to pace attempt starts at the unchanged 10/s ceiling while keeping a single in-flight publish and existing durable FIFO ownership, ACK/cleanup and retry semantics. The current post-ACK gap effectively adds network wait to every send cycle, even when the next row is ready. See `M2_OPTIMIZATION_PROPOSAL.md` for approval scope and tests. M2 remains unimplemented. The empirical outcome of that redesign requires a later approved paired test. No full M11 rerun, production change, push or merge was performed.

`diagnostic-results.json` contains full per-stage and per-cycle metrics, reconciliation and health results. Raw evidence, copied harness and independent analysis are under `evidence/` and `tools/`. `SHA256SUMS` verifies the retained files.
