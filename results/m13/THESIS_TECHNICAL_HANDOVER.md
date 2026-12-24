# DATN final technical handover

This package consolidates the implemented IoT Node–Gateway–Server system and the verified experimental evidence for thesis writing. The physical production system uses the established static Edge policy. M0, M1 and M2 are controlled research models. M2 remains an isolated candidate; it was never deployed in production. Milestone closure, actual experimental results and remaining evidence limitations are identified in the tables below.

## 1. System architecture

```mermaid
flowchart LR
    S[Physical sensors] --> N[ESP32-C3 firmware 1.3.0]
    N -->|Wi-Fi AP, MQTT QoS 1| B[Pi local authenticated Mosquitto]
    B --> G[Pi Gateway: identity, quota, validation, freshness, replay]
    G --> Q[(SQLite replay + Outbox)]
    Q -->|MQTT QoS 1 over verified TLS| M[Ubuntu Server Mosquitto]
    M --> C[Consumer: validate, deduplicate, durable Inbox]
    C --> I[(InfluxDB typed telemetry)]
    I --> D[Grafana dashboards]
```

- **Node** — ESP32-C3 with firmware 1.3.0, physical sensor sampling, registry-defined telemetry, unique message UUID, original UTC source time, local SNTP, retained=false QoS 1 publication and retry of the same serialized snapshot. BME280, AHT2x and INA219 physical measurements were verified. ENS160 support and applicable diagnostics are documented in the contract; the deployed sensor set is described by the physical report.
- **Gateway** — Raspberry Pi Zero 2 W, Debian 13, Python 3.13.5. Local Mosquitto authenticates each device and limits topic access. The bounded ingress queue and single processing worker enforce device identity, per-device token bucket, JSON/schema and range checks, timestamp validity and replay detection. SQLite WAL with FULL synchronous mode atomically stores the replay claim and accepted Outbox payload. FIFO head retention, bounded retries/backoff and deletion after sender PUBACK implement persistent store-and-forward. The process logs reason codes, counters, connection readiness and queue state. The native Wi-Fi Manager, AP, DHCP and time synchronization support connectivity.
- **Server** — Ubuntu VMware guest with Docker Compose `datn-server`, authenticated Mosquitto TLS listener, durable Consumer SQLite Inbox, InfluxDB 2.7.12 and Grafana. The Consumer validates forwarded content, commits durable Inbox before acknowledgement, deduplicates application identity and writes typed values to InfluxDB before marking delivered. Broker PUBACK, durable Inbox acceptance and final Influx persistence are separate observation boundaries.
- **Security and operation** — MQTT 3.1.1, authenticated device identities and ACL, non-retained QoS 1, verified TLS CA and hostname, restricted service identities and bounded resources. Configuration and deployment secrets remain external to source and the evidence archive. The observed physical path uses Pi `test-host` at <LAN-address> and Ubuntu <LAN-address>. AP `wlan1` uses <LAN-address>/24. These are observed deployment addresses, not portable requirements.

Source detail: `references/repository/README.md`, `DATN_DEPLOYMENT_REPORT.md`, `Gateway/docs/SRS.md`, `Gateway/docs/DURABLE_OUTBOX_REPORT.md`, `docs/progress/M04_RELEASE.md`, `experiments/m10/README.md` and `docs/contracts/m04/measurements.json`.

## 2. Implemented models and algorithms

| Model | Processing location | Durable queue unit | Forwarding cadence |
|---|---|---|---|
| M0 | Server validates raw transport occurrence; same ordered source decision semantics | Pi raw binary envelope per occurrence, Server durable occurrence ledger and Inbox | Legacy completion-paced, 10/s cap |
| M1 | Pi static Edge admission; Server receives canonical accepted record | Pi accepted application payload and replay claim; Server Inbox | Legacy completion-paced, 10/s cap |
| M2 | Same static Edge admission and persistence as M1 | Same as M1 | Explicit monotonic attempt-start pacing, 100 ms minimum between new publish starts under 10/s cap |

All three use QoS 1 and bounded durable storage. M2 retains the synchronous worker and one in-flight Paho message-info object, exact bytes, FIFO, retry/reconnect behavior, ACK-before-cleanup and database transaction policy. A retained PUBACK wait cannot re-arm a new-send deadline. The intervention removes the extra post-PUBACK interval on successful new sends. It adds no parallel publisher, transaction batching or increased configured forwarding ceiling. Application duplicate control uses UUID and device identity; MQTT can retransmit. The evidence supports reconciled unique application records in the observed cohorts, not a universal exactly-once delivery guarantee.

Experimental static policy: rate 5 tokens/s/device, burst 10, max past timestamp 120 s, max future 30 s, replay TTL 600 s, 10/s forward cap. Bounded payload 2,048 B, ingress 1,000 slots and 1 MiB, Outbox 10,000 pending or 8 MiB payload with database/WAL/free-space limits. M07 Adaptive is an optional disabled alternative based on queue occupancy and hysteresis, with NORMAL 5 and PRESSURE 2 tokens/s/device. Functional state transitions passed; physical effectiveness remains inconclusive. Keep static policy for M0/M1/M2 comparisons.

## 3. Milestone status and provenance

| Milestone | Evidence-backed disposition | Primary retained record |
|---|---|---|
| M01 | Original VM MVP PASS; 50 cases covering AT01–AT25, six CLI smoke deliveries | `references/repository/Gateway/docs/IMPLEMENTATION_REPORT.md` |
| M02 | Integration PASS, 30 checks, 20 stored IDs, 118 field rows, 26 rejections absent, 17 Grafana queries | `references/repository/docs/INTEGRATION_REPORT.md` |
| M03 | Durable Outbox reliability PASS, 11 checks, 43 unique records and 258 field rows; outage, graceful/SIGKILL recovery, capacity and replay | `references/repository/Gateway/docs/DURABLE_OUTBOX_REPORT.md` |
| M04 | Contract, registry, QoS, firmware, cloud and deployment release qualification recorded PASS through release/handoff | `references/repository/docs/progress/M04_RELEASE.md` and M04 handoff reports |
| M05 | Initial Pi and C3 deployment gates blocked/partial; subsequent physical hardware snapshot qualified Node, Gateway and Server | `references/history/retained-docs/M05_HARDWARE_DEPLOYMENT.md`, `references/repository/DATN_DEPLOYMENT_REPORT.md` |
| M06 | Integration and remote release promotion PASS; M06.5 physical deployment PARTIAL with Wi-Fi Manager/transition qualification blocked by independent management safety | `references/history/milestone-reports.md` |
| M07 | Software/functional ARM passed, physical effectiveness INCONCLUSIVE; static production retained | `references/history/m07-finalization-20261214T092754Z/M07_FINALIZATION_REPORT.md` |
| M08 | System evaluation completed; 60/60 physical records and verified Edge runs; Server-side traffic reference calculated, Adaptive comparison inconclusive | `references/history/m08-system-evaluation-20261214T100124Z/M08_SYSTEM_EVALUATION_REPORT.md` |
| M09 | Inspection and production recovery verification PARTIAL at checkpoint (persistent firewall issue). M10 G01 later verified baseline/persistent rule | `references/history/m09-finalization-20261217T055936Z/M09_FINALIZATION_REPORT.md`, M10 report |
| M10 | COMPLETE; 13/13 gates, both physical M0/M1 paths and isolated restart/outage qualification | `references/history/m10-implementation-20261217T092705Z/M10_IMPLEMENTATION_REPORT.md` |
| M11 | CLOSED WITH DOCUMENTED LIMITATIONS, original PARTIAL, 48/48 verified entries, 8/13 gates passed, 102 historical accepted UUIDs unresolved | `references/history/m11-finalization-20261217T180004Z/M11_FINALIZATION_REPORT.md` |
| M12 | Technical implementation COMPLETE, planned experiments COMPLETE, original PARTIAL, CLOSED WITH DOCUMENTED EXCEPTION by user authorization | `M12_REPORT.md`, `M12_RESULTS.json`, `evidence/m12-audit` |
| M13 | See final technical follow-on disposition below | `M13_REPORT.md` |

| Revision | Meaning |
|---|---|
| `3689787605ae737ee282fc68fdcb3d3a813f3b19` | Protected physical deployment snapshot |
| `0e91a32f62d407231c543d4a145bf7f8c3b480c4` | Qualified production M06.5 Gateway implementation |
| `15194a8428b5fc040e691c27a5ce7a0d9fbdfc04` | M07 main merge / M08 experimental reference |
| `aac682a938754192555fa98529134c3acde5d1a5` | Frozen M0/M1 baseline, M10 and M11 |
| `ce021a552f584c87c4b65375d74839c5cbafadce` | M2 candidate M12 |

Git worktrees `~/DATN`, `~/DATN-integration`, `~/DATN-M12` preserve those histories. Read archived source-package hashes, tree IDs and the M2 diff in `source-provenance.json` and `candidate.diff`. The candidate is local and experimental. Do not equate a source revision or reference image with all historical installed runtime versions.

## 4. Measurement methodology

The production physical Node is the end-to-end real sensor reference. Controlled benchmarks use deterministic MQTT publishers on the isolated Pi broker (18885), the isolated Ubuntu TLS broker (18887), pinned Consumer image, fresh run-scoped credentials/CA/SQLite/Inbox/Influx state, and bounded trace and capture collection. Management SSH uses Wi-Fi; capture is an IPv4 direction-specific filter of only the experimental TLS flow. Production listeners and data are protected from experiments. M11 main windows are 60 s warm-up and 180 s offer; M12 and the bounded M13 follow-on use 5 s idle, 15 s warm-up, 60 s offer, 300 s maximum drain; recovery rows use 20 s offer and planned 30 s controlled outage. Two devices publish 5/s each at target, 1/s each at low M12 load. Seed 20261117 and fixed monotonic schedule control fixture UUIDs, payload values, ordering and offsets. Timestamps are generated at publication. All valid rows use the same application input across matched tests.

- Offered rate is publisher attempts divided by seconds of the fixed offer window. Confirmed rate is sender `FORWARDED_CONFIRMED` events during the window. Stored fixed-window rate is successful typed Influx writes during that window. Warm-up remnants may enter these counts. Cohort storage counts only offered UUIDs written in the window. Ultimate delivery includes drain.
- Outbox/spool peak is maximum sampled pending row count. Raw transport rows and accepted application rows have different semantics. Queue growth and drain distinguish offered load from realized service rate.
- Same-host latency uses monotonic timestamps. Commit-to-first-send includes the offered cohort through drain. Queue residence and PUBACK percentiles are stage-specific. Controlled cross-host latency uses paired Chrony uncertainty, not a precise physical Node publish-to-Influx latency. Sum the two run bounds before interpreting a paired cross-host latency difference.
- CPU seconds sum observed user/system process tick deltas over the sampled offer interval. Memory peak is the experimental Pi cgroup sampled maximum across the run. CPU and RSS scopes remain separate. Captured IPv4 bytes are original IP lengths in both directions over the fixed offer interval, include TCP control/retransmission and encrypted traffic, and do not establish Wi-Fi airtime or isolate TLS overhead.
- Historical M11 cohorts differ in management path/power saving. Compare matched within-cohort results. M12 target means are equal-duration arithmetic means of verified pair A and B, not pooled percentiles or a significance test. M13 is a single additional matched 60-second M0 target run if its verifier passes. Its difference from two M1/M2 means is descriptive and unequal replication remains a limitation.

See `references/history/m11-finalization-20261217T180004Z/metric-definitions.md`, M12 report, M12/M13 matrix and exact JSON/CSV datasets. The source archive index records prior SHA-256, path, bytes and archive integrity checks. Existing sanitized archives and private raw evidence remain in their original local locations. The consolidated package includes the selected thesis-source reports, figures and datasets and verified new evidence.

## 5. Prior verified experimental findings

### Physical and reliability

- M06.5 normal physical 23/23 joined. Five physical messages durably buffered during 48.204 s Server MQTT outage then delivered; last selected confirmation 15.288 s after broker start and first observed zero Outbox within 16.320 s. M08 and M11 each observed a 600-second real Node cohort, 60/60 stored. These are distinct observations.
- M09 recovery 1,145 reconstructed pre-reconnect accepted UUIDs all verified forwarded and delivered. Last cohort confirmation 165.912 s after MQTT reconnect; separately 60/60 fresh records. M09 persistent startup firewall issue was recorded; M10 G01 passed subsequent verification.
- M10 isolated physical qualification: 14 inputs per model, eight valid per model persisted, no invalid/replay storage, M0 seven raw rows and M1 four valid rows recovered across restart, final queues empty. 268 Gateway cases, 146 default Server cases, 49 M10 cases passed. Optional scenarios/installed-service checks excluded as recorded.
- M11 final dataset 48/48 selected completions out of 61 attempts, 11 aborted and 13 replacement entries. Original G10 historical abort remains 102/1,492 accepted records unresolved (1,390 confirmed delivered). A separate later replay of 102/102 timestamp-adjusted source records passed; this tests recovery capability and does not establish original delivery. G10 production cohort 5/5 and G12 independent 1,650/1,650 also passed.
- M12 eight verified rows delivered all 4,000 accepted run-scoped records. Historical M2 abort 661 attempts, 31 quota rejections, 630 accepted: 558 originally persisted and 72 later replayed from the exact preserved Outbox copy into a separate isolated sink, with unchanged original timestamps and digests. Total across M12 selected and historical attempts 4,630 accepted and verified delivered, no unresolved accepted identities within those cohorts. Distinguish from earlier M11 history. Outage 151 rows pending before reconnection and restart 160 rows matched across PIDs; both 350/350 source records persisted, zero final pending.

### Edge versus centralized processing (M11)

| Composition | Comparable pairs | Median actual IPv4 byte change M1 vs M0 | Persisted valid per offer |
|---|---:|---:|---:|
| Clean | 3 | -17.78% | 360/360 each |
| Mixed | 3 | -35.21% | 270/270 each |
| Noisy | 2 | -53.73% | 180/180 each |

A third Noisy pair is individually verified but differs in management cohort, so excluded from paired aggregate. M08's calculated raw-forwarding reference is not measured centralized traffic. The M11 actual M0 includes binary raw-envelope overhead; the M1 canonical metadata alters payload sizes. Different byte boundaries explain why M08 Clean application payload can increase while M11 actual IP bytes decrease. Seven of eight comparable composition p95 differences were within summed clock uncertainty. Do not claim a general cross-host latency advantage. At two-device 10/s in M11 180-second offer, M0 stored 9.18/s and M1 8.33/s during offer, with peaks 195 and 391; both ultimately persisted 1,800 offered records. These longer windows are supporting context, not pooled with M12.

### M12 final M1/M2 pair means

| Metric | Unit | M1 | M2 | Change |
|---|---|---:|---:|---:|
| Confirmed fixed-window | messages/s | 8.575 | 9.233 | +7.68% |
| Stored fixed-window | messages/s | 8.583 | 9.225 | +7.48% |
| Offer-cohort stored during offer | messages/s | 8.183 | 9.017 | +10.18% |
| Peak sampled pending | rows | 107.000 | 57.000 | -46.73% |
| Offer pending growth | rows | 83.500 | 44.500 | -46.71% |
| Drain | s | 16.151 | 11.607 | -28.13% |
| Ingress p95 | ms | 102.592 | 177.803 | +73.31% |
| Commit to first send p95 | ms | 12155.527 | 5956.733 | -51.00% |
| PUBACK p95 | ms | 36.617 | 95.700 | +161.35% |
| Pi sampled CPU | s | 8.970 | 9.670 | +7.80% |
| Ubuntu sampled CPU | s | 2.435 | 3.640 | +49.49% |
| Pi peak cgroup memory | bytes | 27289600.000 | 28514304.000 | +4.49% |

Low load both 2.00 confirmations/s with sampled pending zero. Pair A achieved 8.50/9.28 confirmations/s and Pair B 8.65/9.18. Peak pending was 113/51 and 101/63 respectively. All selected records delivered after drain. The M2 mechanism improves cadence and reduces backlog in both pairs while measured ACK and ingress p95 increase. The same synchronous worker, radio conditions and ACK variability remain relevant. G12 cap-8 diagnosis supported the cadence mechanism; no saturation or causal resource-isolation claim is made.

### M13 bounded follow-on result

The retained M12 handover explicitly specifies adding one M0 target under an equivalent physical cohort. The original separately authored roadmap was not available locally or via Drive search, so the original unspecified acceptance gates remain unverified. The follow-on passed a fresh physical qualification, one M0 workload, exact source and typed storage audit, and final production verification. The 600 offered and 150 warm-up records all persisted. The 60-second M0 measurement includes 2,297 captured packets, zero drops and 513,414 offer-window IPv4 bytes. The table compares the single M0 observation with means of two M1/M2 observations. This is a descriptive, matched-input comparison across recorded epochs.

| Metric | M0 (n=1) | M1 (n=2) | M2 (n=2) |
|---|---:|---:|---:|
| Offered/s | 10.000 | 10.000 | 10.000 |
| Confirmed/s fixed window | 8.833 | 8.575 | 9.233 |
| Stored/s fixed window | 8.817 | 8.583 | 9.225 |
| Offer-cohort stored/s | 8.550 | 8.183 | 9.017 |
| Offer IPv4 bytes (B) | 513414.000 | 379068.500 | 410175.000 |
| Peak pending rows | 86.000 | 107.000 | 57.000 |
| Offer pending growth | 69.000 | 83.500 | 44.500 |
| Drain (s) | 11.799 | 16.151 | 11.607 |
| Ingress p95 (ms) | 26.556 | 102.592 | 177.803 |
| Commit to send p95 (s) | 8.944 | 12.156 | 5.957 |
| PUBACK p95 (ms) | 33.575 | 36.617 | 95.700 |
| Pi CPU (s) | 6.200 | 8.970 | 9.670 |
| VM CPU (s) | 3.470 | 2.435 | 3.640 |
| Pi cgroup peak (MiB) | 24.352 | 26.025 | 27.193 |

M2 has the highest measured service rate and lowest peak pending in this descriptive comparison, while M0 uses less Pi CPU and has lower ingress tail. M0 pending is raw occurrences, M1/M2 pending is application records. M11 earlier measured composition comparisons remain the stronger repeated RQ1 network evidence. The source records and fixture comparison are in the M13 run directory, and the numeric data are supplied without rounding in `M13_target_comparison.csv` and `M13_comparison.json`.

## 6. Figures and datasets suitable for thesis writing

| Asset | Location in package | Interpretation |
|---|---|---|
| Architecture | Mermaid diagram in this document; `references/repository/DATN_DEPLOYMENT_REPORT.md` | Physical component boundary and production dataflow |
| M07 state/recovery and timing figures | `references/history/m07-finalization-20261214T092754Z/charts/` | Optional Adaptive functional and diagnostic results, pressure comparison aborted |
| M08 chart 01–12 | `references/history/m08-system-evaluation-20261214T100124Z/charts/` | Static performance, latency, filtering, outage, asymmetric-device and calculated Edge reference; inspect chart captions |
| M11 chart 01–09 and cohort-specific variants | `references/history/m11-finalization-20261217T180004Z/charts/` | Actual paired IP bytes, sweep, latency, resources, quality, recovery, burst and stage tails |
| M11 datasets | Same M11 directory, throughput, traffic, resource, latency, data-quality, paired and reliability CSVs and experiment-results JSON | Select comparable verified entries, use measurement definitions |
| M12 pair means and data | `M12_target_means.csv`, `M12_RESULTS.json`, source M12 ZIP | Final two-pair M1/M2 table, raw traces and typed checks in original archive |
| M13 three-model target | `M13_target_comparison.csv`, `M13_comparison.json`, `evidence/01-m0-target/` | Descriptive target comparison and complete M0 run evidence |

Existing chart files are supplied as PDF and PNG where available. No verified production dashboard screenshot was found in the retained selected evidence. The report includes actual Grafana query verification and the tracked dashboard definition remains in the repository; a screenshot may be captured from the running system during thesis preparation if required.

## 7. Known limitations and exceptions

- Original M12 acceptance is PARTIAL for historical production-health failure; authorized closure is CLOSED WITH DOCUMENTED EXCEPTION. All planned experimental rows and historical accepted obligations are accounted for. The first failed M12 B attempt's 31 quota rejects remain documented. No retroactive PASS.
- M11 historical G10 102 accepted UUIDs remain unknown despite a separately successful timestamp-adjusted replay. M11 cohort differences limit pooled composition/sweep inference; the 48 verified entries remain individually valid.
- M07 optional adaptive physical effectiveness is inconclusive. Deployment Wi-Fi independent-management qualification has historical untested/blocked cases. Do not treat a healthy current AP as proof of every Wi-Fi failover behavior.
- Short M12/M13 windows, one physical Pi and Ubuntu guest, variability of WLAN/ACK timing, synchronous worker sharing, sample resolution, trace overhead and unequal M13 replication limit generalizability. Forwarding policy and quota are deliberate load limits; hardware saturation remains unidentified.
- Physical Node clock-to-publish timestamp is not independently bounded. Exact physical end-to-end latency is unavailable. Cross-host synthetic latency includes stated clock bounds. IPv4 capture bytes are not airtime or separable TLS overhead. MQTT PUBACK is not final Influx persistence.
- Original separately authored M13 roadmap is unavailable; formal gates beyond the retained M12 handoff cannot be checked. The documented technical follow-on and the thesis handover are complete. No speculative extra feature, benchmark or dependency was introduced.

## 8. Reproduction and final production

Original source archives remain intact and their verified SHA-256 and absolute paths are recorded in `references/source-archives.json`. The final ZIP contains selected sanitized source archives and direct thesis assets; private raw databases and packet captures remain local in original evidence directories. Verify its manifest and external SHA-256 before reuse. Run scripts require the existing pinned repository worktrees, Python/Paho, Docker Compose, Mosquitto, direct pinned SSH and active testbed. `tools/audit-m12.py` audits the preceding M12 raw evidence without replay. `tools/compare-m13.py` reproduces final numeric comparison from this directory. `tools/run-m13.py` documents the exact physical procedure; rerunning it requires a new empty evidence directory and fresh qualification. The archived matrices and current verifications suffice to reproduce the reported analysis without repeating experiments.

Final production postflight PASS. Seven fresh real Node messages reconciled, zero Gateway and Inbox pending, both SQLite integrity checks ok, all production container identities and service configuration hashes unchanged. M13 guard 24/24 healthy; qualification 59/59 healthy. Three observed Pi ICMP misses during M0 did not trigger a stop. Cleanup verified no experiment services, processes or listeners active. Production remained in its existing static configuration. No repository changes or new deployment.
