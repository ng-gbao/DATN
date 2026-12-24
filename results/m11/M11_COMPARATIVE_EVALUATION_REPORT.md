# M11 comparative evaluation

**Xây dựng hệ thống gồm IoT Node, IoT Gateway và Server**

**PARTIAL.** Qualified M10 commit aac682a938754192555fa98529134c3acde5d1a5. Baseline code and model policies were held fixed. M0 places application decisions on Ubuntu. M1 places static application decisions on the Pi. No M2 work was performed.

**Execution.** 48 frozen entries and 48 verified completions across 61 execution attempts. The ledger retains 11 aborted, 0 censored and 0 unexecuted entries. The first capture quoting failure was retained as two aborted smoke attempts. The corrected BPF filter excluded unrelated traffic. Primary pairs use the frozen 60-second warm-up and 180-second offer windows. Complete-cohort delivery includes drain, while achieved rates and primary IP-byte metrics use the fixed offer window.

Verified run cohorts: direct-wifi-powersave-off: 5, direct-wifi-powersave-off-icmp5: 2, historical-direct-ssh: 41. New-cohort power saving differs from the historical configuration; management path selection is recorded. Paired differences exclude cross-cohort pairs; cohort equivalence has not been established. Individual new-cohort measurements remain in the CSV and JSON results. The execution_epoch field identifies the final continuation separately from prior direct-Wi-Fi runs.

**Physical reference.** 60 Node records observed, 60 reconciled into Influx over 600 seconds. The source reporting interval median was 10.007 seconds. Short isolated smoke traffic overlapped part of the passive production observation and is excluded from its source cohort. Exact physical publish-to-Influx latency is unavailable.

## RQ1. Paired network, latency and quality

| Scenario | Rep | M0 IP bytes | M1 IP bytes | M1 change | M0 stored | M1 stored |
|---|---:|---:|---:|---:|---:|---:|
| clean | 1 | 434,864 | 346,270 | -20.4% | 360 | 360 |
| clean | 2 | 422,826 | 349,044 | -17.4% | 360 | 360 |
| clean | 3 | 428,186 | 352,070 | -17.8% | 360 | 360 |
| mixed | 1 | 482,939 | 262,844 | -45.6% | 270 | 270 |
| mixed | 2 | 401,410 | 260,054 | -35.2% | 270 | 270 |
| mixed | 3 | 413,195 | 273,524 | -33.8% | 270 | 270 |
| noisy | 1 | 377,771 | 172,664 | -54.3% | 180 | 180 |
| noisy | 2 | 380,011 | 177,988 | -53.2% | 180 | 180 |

| Composition | Pairs | Median IP-byte change M1 vs M0 (%) | Range (%) |
|---|---:|---:|---:|
| clean | 3 | -17.78 | -20.37 to -17.45 |
| mixed | 3 | -35.21 | -45.57 to -33.80 |
| noisy | 2 | -53.73 | -54.29 to -53.16 |

| Scenario | Rep | Source bytes (M0 / M1) | M0 binary metadata bytes | M1 forwarded bytes | Pi CPU s (M0 / M1) | VM CPU s (M0 / M1) |
|---|---:|---:|---:|---:|---:|---:|
| clean | 1 | 221,040 / 221,040 | 116,640 | 262,080 | 5.46 / 9.49 | 2.92 / 2.47 |
| clean | 2 | 221,040 / 221,040 | 115,920 | 262,080 | 5.60 / 9.44 | 3.95 / 2.62 |
| clean | 3 | 221,040 / 221,040 | 115,920 | 262,080 | 5.63 / 9.31 | 4.15 / 3.38 |
| mixed | 1 | 197,502 / 197,502 | 116,640 | 197,640 | 5.48 / 8.49 | 2.49 / 2.67 |
| mixed | 2 | 200,514 / 200,514 | 115,920 | 195,480 | 5.67 / 8.48 | 2.96 / 2.07 |
| mixed | 3 | 199,510 / 199,510 | 115,920 | 198,180 | 5.51 / 8.42 | 3.02 / 3.02 |
| noisy | 1 | 175,470 / 175,470 | 116,640 | 128,340 | 5.56 / 7.34 | 3.27 / 2.40 |
| noisy | 2 | 175,972 / 175,972 | 115,920 | 131,580 | 5.57 / 7.42 | 2.21 / 1.62 |

CPU measurements sum compatible measured processes on each host over their sampled part of the offer window. They exclude production services, publisher, SSH collection and capture CPU. Different process scopes are explicit in the resource table.

The measured IP totals include only the isolated observed flow. Application bytes, raw binary envelope bytes and reconstructed QoS 1 frame lengths are in the run tables. They are nested within the wire totals. The offer-window byte count includes the applicable outage, TCP control traffic and detected retransmissions. TLS and encrypted control overhead are unresolved. These data do not measure airtime.

| Scenario | Rep | M0 p95 (ms) | M1 p95 (ms) | M1 minus M0 (ms) | Combined bound (ms) | Interpretation |
|---|---:|---:|---:|---:|---:|---|
| clean | 1 | 224.40 | 220.27 | -4.13 | 270.28 | Within clock bound |
| clean | 2 | 222.01 | 218.96 | -3.05 | 282.72 | Within clock bound |
| clean | 3 | 214.38 | 222.28 | 7.90 | 270.72 | Within clock bound |
| mixed | 1 | 731.93 | 221.17 | -510.76 | 269.77 | Exceeds clock bound |
| mixed | 2 | 208.23 | 216.59 | 8.36 | 279.82 | Within clock bound |
| mixed | 3 | 217.45 | 252.09 | 34.64 | 272.87 | Within clock bound |
| noisy | 1 | 212.86 | 217.78 | 4.92 | 279.47 | Within clock bound |
| noisy | 2 | 204.80 | 219.85 | 15.05 | 277.16 | Within clock bound |

7 of 8 paired p95 differences fell within the summed pair clock estimate. The first Mixed pair exceeded the clock bound. Reproducibility depends on results across repetitions and the shared-load conditions. The maximum measured bound across retained runs was 146.90 ms. Excluded identical-digest joins and per-stage sample counts are retained. Compare same-host durations separately.

The typed persistence oracle found 0 completed runs with invalid, unresolved or mismatched durable outputs. A historical interrupted attempt retains 102 unreconciled accepted UUIDs. The G10 reconciliation artifact records the durable commit and final delivery evidence. The ratio of stored records to structurally valid input is distinct from delivery of application-accepted records under quota. Per-host CPU seconds, process RSS, cgroup memory, ingress, pending state and DB/WAL are reported separately. The calibration includes 4 matched-profile completed trace-on/off runs. A small calibration is not used to subtract overhead.

## RQ2. Load, burst and recovery

| Rate case | Model | Offered/s | Accept/s | Stored/s | Quota rejects | Pending peak |
|---|---|---:|---:|---:|---:|---:|
| sweep-0.1 (historical-direct-ssh) | M0 | 0.10 | 0.10 | 0.10 | 0 | 0 |
| sweep-0.1 (historical-direct-ssh) | M1 | 0.10 | 0.10 | 0.10 | 0 | 0 |
| sweep-1 (historical-direct-ssh) | M0 | 1.00 | 1.00 | 1.00 | 0 | 0 |
| sweep-1 (historical-direct-ssh) | M1 | 1.00 | 1.00 | 1.00 | 0 | 0 |
| sweep-12 (direct-wifi-powersave-off) | M0 | 12.00 | 5.00 | 5.01 | 976 | 705 |
| sweep-12 (direct-wifi-powersave-off) | M1 | 12.00 | 5.00 | 5.00 | 1260 | 2 |
| sweep-3 (historical-direct-ssh) | M0 | 3.00 | 3.00 | 3.00 | 0 | 0 |
| sweep-3 (historical-direct-ssh) | M1 | 3.00 | 3.00 | 3.00 | 0 | 0 |
| sweep-5 (historical-direct-ssh) | M0 | 5.00 | 4.99 | 4.98 | 2 | 9 |
| sweep-5 (historical-direct-ssh) | M1 | 5.00 | 5.00 | 5.00 | 0 | 1 |
| sweep-8 (direct-wifi-powersave-off) | M0 | 8.00 | 5.00 | 5.00 | 540 | 2 |
| sweep-8 (direct-wifi-powersave-off) | M1 | 8.00 | 5.00 | 5.00 | 540 | 0 |
| sweep-two (direct-wifi-powersave-off-icmp5) | M0 | 10.00 | 9.18 | 9.18 | 0 | 195 |
| sweep-two (direct-wifi-powersave-off-icmp5) | M1 | 10.00 | 10.00 | 8.33 | 0 | 391 |

All seven pairs achieved their frozen offered rates. The historical 0.1–3/s pairs stored at offered rate, while 5/s M0 rejected two records and M1 stored all 900. In the power-saving-OFF cohort, 8/s and 12/s M1 each accepted and stored 5/s with 540 and 1,260 quota rejects. M0 forwarded all raw occurrences. At 12/s it peaked at 705 pending, stored about 5/s during offer and ultimately stored 1,184 measurement records after drain, with 976 quota rejects. Processing-time quota decisions shift as the raw spool drains. The frozen quota is 5/s/device with burst allowance 10, and the forwarding ceiling is 10/s. The two-device amended cohort offered 10/s, with both models ultimately storing all 1,800 measurement records. M1 accepted 10/s and stored 8.33/s during offer, while M0 accepted and stored 9.18/s during offer. Their peak pending counts were 391 and 195. Both drained completely. The observed fixed-window deficit and backlog demonstrate a service constraint under the tested schedules. Quota, configured forwarding pacing, worker work and network timing jointly constrain these observations. Hardware saturation cannot be isolated from them. A unified service curve requires comparable cohort conditions.

| Model | Offered | Valid stored | Quota rejections | Ingress slot peak | Pending peak | Invalid stored |
|---|---:|---:|---:|---:|---:|---:|
| M0 | 755 | 748 | 7 | 3 | 32 | 0 |
| M1 | 755 | 730 | 25 | 13 | 8 | 0 |

| Scenario | Model | Offered during outage | Peak pending rows | Uplink ready observed (ms) | First recovery cleanup (ms) | Last affected cleanup (ms) | Cross-PID rows | Pending at end |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| outage | M1 | 60 | 45 | 1,812.17 | 1,120.25 | 6,298.20 | 0 | 0 |
| outage | M0 | 60 | 62 | 1,848.07 | 1,079.44 | 7,719.78 | 0 | 0 |
| restart | M0 | 61 | 41 | 4,027.90 | 3,657.62 | 7,175.35 | 30 | 0 |
| restart | M1 | 62 | 32 | 4,265.43 | 4,190.32 | 6,867.74 | 24 | 0 |

The single-worker timeline shows forward/queue overlap in 8 completed M1 runs across the recorded cohorts. The p95 stage breakdown, queue peaks and outage recovery timelines are in companion reports and tables. A configured rate or observed point of queue growth does not establish maximum hardware capacity. Reconnect and last affected cleanup are reported from isolated broker control events, with application and raw spool boundaries kept distinct.

Retain M1 and run a focused diagnostic before selecting M2. The available evidence does not justify changing worker ownership or persistence policy.

## Acceptance gates

- **M11-G01 PASS**
- **M11-G02 PASS**
- **M11-G03 PARTIAL**
- **M11-G04 PARTIAL**
- **M11-G05 PASS**
- **M11-G06 PASS**
- **M11-G07 PASS**
- **M11-G08 PASS**
- **M11-G09 PASS**
- **M11-G10 FAIL**
- **M11-G11 PARTIAL**
- **M11-G12 PARTIAL**
- **M11-G13 PASS**

## Threats to validity

One physical Pi and one VMware guest provide a fixed testbed. OS page cache, shared radio conditions, clock uncertainty and trace overhead affect timing. The physically observed Node served as a reference, while paired runs used deterministic controlled MQTT publishers with fresh timestamps. Packet capture and management were concurrent but the filter excludes management traffic. Trace loss, capture drops, clock intervals, phase boundaries, aborted runs and any safe censoring are retained with the run. No statistical significance claim is made.

## Two-device comparison under the amended ICMP guard

Five consecutive misses trigger abort. This changes interruption eligibility. Differences apply only within this pair. Probe counts include setup and shutdown. The fixed offer lasts 180 seconds. Admission and delivery totals include warm-up and drain. CPU seconds sum measured process roles in the offer window.

Qualification recorded 7/293 failed probes. Longest sequence 1.

M1 recorded 4/282 failed probes. Longest sequence 1.

M0 recorded 0/265 failed probes. Longest sequence 0.

| Metric | M0 | M1 |
|---|---:|---:|
| probes | 265 | 282 |
| failed | 0 | 4 |
| longest | 0 | 1 |
| accepted | 2400 | 2400 |
| delivered | 2400 | 2400 |
| stored | 2400 | 2400 |
| unreconciled | 0 | 0 |
| rejected | 0 | 0 |
| forwarded | 2400 | 2400 |
| pending | 0 | 0 |
| inbox pending | 0 | 0 |
| offer stored | 1800 | 1800 |
| goodput | 9.178 | 8.333 |
| p95 | 20311.81 | 42205.36 |
| clock bound ms | 142.84 | 142.79 |
| ipv4 | 1566131 | 1115011 |
| peak outbox | 195 | 391 |
| peak inbox | 2 | 2 |
| pi peak MiB | 31.17 | 35.69 |
| pi cpu s | 20.77 | 30.18 |
| ubuntu cpu s | 10.92 | 13.12 |

Goodput is fixed-window writes/s. Latency p95 is publisher to Influx in ms. IPv4 is bidirectional offer bytes. M0 forwards raw occurrences before Server policy decisions. M1 applies policy before forwarding. Historical G10 retains 102 unresolved UUIDs.
