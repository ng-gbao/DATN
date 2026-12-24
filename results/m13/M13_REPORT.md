# M13 — Final comparative evidence and technical handover

**Technical execution PASS for the retained M13 follow-on scope.** The documented M12-readiness follow-on M0 target experiment, validated reuse of M1/M2 results, final production verification and thesis-ready technical handover are complete. The original separately authored `HANDOVER_DATN_TRIEN_KHAI(1).md` roadmap was referenced in the retained M09 draft but is absent from the local checkout, retained archives and accessible Google Drive title searches. The precise original M13 milestone definition and any additional original acceptance gates therefore cannot be attested independently. No additional milestone requirements were inferred or invented. Formal original-roadmap acceptance remains unverified; the evidence-backed scope below passed.

## Scope and source

The original M12 `M13_READINESS.md` preserved in `evidence/m13-source-readiness.md` specifies adding M0 at the M12 two-device target workload under an independently verified comparable physical cohort, reusing the M12 M1/M2 pairs if the cohort remains comparable. It allows a contemporaneous matched three-model block if the cohort changes, and mixed/noisy or burst/quota follow-on only when required by the M13 scope. Current preflight matched M12 postflight Pi boot and service identity, Ubuntu boot and all four production container identities, same direct-Wi-Fi power-saving-off ICMP-5 cohort and addresses. The independent five-minute qualification passed with 30/30 physical records, 59/59 healthy watcher samples and a 5.262 s maximum guard gap. M11 composition/sweep/burst/recovery and M12 recovery/paired data are reused. No M1/M2 experiment or full test suite was repeated.

The M13 controller uses the original isolated M12 runner with the existing M0 source mapping to the frozen baseline `aac682a938754192555fa98529134c3acde5d1a5` and the M0 raw topic. All other safety limits, pins, source hashes, image, fixture, scheduling, listeners, storage and capture behavior were reused unchanged. Minimal edits exist only in this local evidence directory's `tools/runner.py` and new `tools/run-m13.py`. `tools/compare-m13.py` reproduces the common-window comparison exactly. No repository algorithm, production configuration, dependency or image changed.

## Physical result

| Item | Measured |
|---|---:|
| Offered load | 10.00 messages/s, 2 devices × 5/s |
| Idle / warm-up / offer | 5 / 15 / 60 s |
| Total attempted / accepted / typed delivered | 750 / 750 / 750 |
| Offer cohort eventually stored | 600/600 |
| Final pending | 0 |
| Captured packets / kernel drops | 2297 / 0 |
| Captured fixed-offer IPv4 bytes | 513,414 B |
| Controlled publish-to-Influx p95 | 9,097.04 ms |
| Cross-host clock bound | 144.19 ms |
| Spool peak / drain | 86 rows / 11.80 s |

Both the original M11 verifier and independent source-to-Spool-to-Consumer-to-typed-Inbox/Influx verification passed. All 750 exact input application UUIDs, measurements, order, phase and offsets match the M12 four target fixture records after removing source timestamp. There were 750 raw spool commits and 750 confirmed forwards, with all 750 accepted and stored, zero remaining pending, no unintended repeat or invalid record. Source hashes were verified before execution and publishing. The raw spool DB passed integrity. The run completed once.

## Three-model target comparison

The M0 result is one 60-second run; M1 and M2 values are means of two independently verified M12 runs each. Workload and cohort match, epochs differ. All models ultimately stored 600/600 offer records. Report the unequal repetition and descriptive comparison explicitly. The pending units are raw transport rows in M0 and accepted application Outbox rows in M1/M2. Figures for RQ1 M0/M1 Clean/Mixed/Noisy transport and RQ2 broader sweep, burst and recovery exist in M11, with historical cohort limits.

| Metric | M0 | M1 | M2 |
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

M2 had the highest observed fixed-window confirmation and store rate, and the lowest pending peak. M0 used the least Pi sampled CPU and had lower ingress p95. M1 and M2 measured less offer-window IPv4 traffic than the M0 run. Because realized service rates differ within fixed windows, offer-window wire byte totals include varying counts of actual messages, control and retransmit bytes. This is descriptive evidence alongside the equivalent fixture and M11 composition comparisons, not a universal traffic-saving claim or proof of hardware saturation.

## Acceptance and production restoration

| Retained M13 objective | Result |
|---|---|
| M12 administratively closed with documented historical exception | PASS |
| Comparable management cohort and fresh production qualification | PASS |
| M0 same two-device target workload, pinned source and model policy | PASS |
| Exact source, occurrence ledger, accepted application UUID and typed storage reconciliation | PASS |
| Final comparative metrics and retained M01–M12 evidence | PASS |
| Current production postflight and service cleanup | PASS |
| Original separately authored roadmap acceptance gates | UNVERIFIED, source unavailable |

The M13 experiment watcher had 24/24 healthy samples, maximum gap 5.227 s. Pi recorded 95/95 ready at sampled instants, with 3 ICMP misses and no abort. Production preflight and postflight each reconciled 7/7 fresh physical Node messages. Gateway acceptance and confirmation grew from 377/377 to 431/431 with zero retry, forward failure or pending at both snapshots. Production and Server DB checks returned `ok`, zero pending, and existing backup remained available. Pi boot/PID/invocation and Ubuntu boot/container identities stayed unchanged. Configuration/service hashes match M12 postflight. All four Server containers remain healthy. No experiment unit, scheduler, monitor, TCP capture or experimental listener remains active.

Thesis technical material is ready in `THESIS_TECHNICAL_HANDOVER.md`, `M13_comparison.json`, `M13_target_comparison.csv`, `M12_target_means.csv`, updated M12 report, underlying experiment evidence, and the original source archives. No source commit, deployment, merge or push occurred.
