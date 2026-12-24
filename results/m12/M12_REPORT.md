# DATN M12 — physical validation and final acceptance

**Final status: PARTIAL.** All eight planned experiment rows now have verified completed evidence. Every remaining physical experiment and the separate 72-message recovery completed during this session. The original mandatory continuous-production-health criterion remains failed because of the documented previous physical-write deadline violation. The resumed campaign and restored production passed their applicable checks. The historical aborted attempts and quota rejections remain in the record. No M13 work was started.

## Provenance and execution

The VM was verified at <LAN-address> and Pi `test-host` at <LAN-address> using pinned direct Wi-Fi SSH. Baseline M1 is `aac682a938754192555fa98529134c3acde5d1a5`; M2 is `ce021a552f584c87c4b65375d74839c5cbafadce` (tree `00988910333acc196aa0c46fb53ac7b30a84887c`). Both Git worktrees are clean. The isolated consumer image and exact Git package hashes match the recorded provenance. The prior 278 Gateway and 48 equivalence tests were retained, with no full rerun. Original evidence passed its SHA-256 manifest verification. The original M12 report, previous results, aborted raw evidence, and original archive checksum are preserved in `evidence/historical-aborted` and the original checkpoint directory.

Preflight passed with 6 fresh physical UUIDs. Production Gateway and Server database integrity checks returned `ok`, with zero pending. The Pi's production SQLite backup was present. Production service configuration hashes, service identity, and Server container identities remained unchanged through postflight. Both five-minute recovery qualifications passed with 30/30 fresh physical UUIDs each, 59/59 healthy guard samples each, and identical runtime identities. Their maximum guard gaps were 5.212 and 5.149 seconds. The first qualification attempt had overlapped the preflight observer and was refused by Mosquitto's existing maximum connection limit. Both observers were subsequently run sequentially and the qualification monitor was confirmed stopped. No broker protection was changed.

## Accepted experiment inventory

| Run | Disposition | Source attempts | Accepted | Confirmed typed delivery | Final pending |
|---|---|---:|---:|---:|---:|
| 01-m1-low | PASS | 150 | 150 | 150 | 0/0 |
| 02-m2-low | PASS | 150 | 150 | 150 | 0/0 |
| 03-m1-target-a | PASS | 750 | 750 | 750 | 0/0 |
| 04-m2-target-a | PASS | 750 | 750 | 750 | 0/0 |
| 05-m2-target-b | PASS | 750 | 750 | 750 | 0/0 |
| 06-m1-target-b | PASS | 750 | 750 | 750 | 0/0 |
| 07-m2-outage | PASS | 350 | 350 | 350 | 0/0 |
| 08-m2-restart | PASS | 350 | 350 | 350 | 0/0 |

All six normal rows and both recovery rows retained the original workloads, rate ceiling, seed, measured windows and order. Pair B was rerun once in a fresh epoch as specifically authorized. The historical M2 B attempt had 661 source PUBACKs, 31 quota rejections, 630 durable accepts and 558 verified deliveries; the historical M1 B attempt stopped before publishing. The accepted campaign totals 4,000 attempted, accepted and typed persisted application records, including warm-up. Across accepted and interrupted runs, 4,661 source attempts produced 4,630 accepted records and 31 quota rejections. After the separate pending recovery, all 4,630 accepted records have a verified disposition. This counts run-scoped application records because deterministic fixture UUIDs recur across isolated runs. No unintended duplicates or missing accepted records were found within the reconciled cohorts.

The outage completed physically before its first verifier reported an offer-window IP-byte mismatch. The analyzer had summed the entire outage bucket, including traffic after the original offer cutoff, whereas the independent verifier checked the strict offer interval. The minimal correction counts offer bytes only within the fixed time window and preserves the full outage traffic bucket. All six previously accepted normal-run verifier outputs were reproduced exactly, and the outage passed from its existing capture (1,116 packets, zero kernel drops, 36,721 offer-window bytes). Both original failed verifier outputs are retained. No physical rerun or threshold change was needed. Restart subsequently passed under the corrected accounting. The original run definitions and source code were unchanged.

## Final M1/M2 comparison

Both target pairs have identical fixture identities and schedules within each pair. The low control remained at 2.00 confirmations/s for both variants with zero sampled pending. Target-A M1/M2 confirmation rate was 8.50/9.28 per second, with peak pending 113/51. Target-B M1/M2 rate was 8.65/9.18 per second, with peak pending 101/63. The prior Pair A result was preliminary. The following table gives the final equal-duration arithmetic means across the two verified target pairs, using the original 60-second offer windows. Percentile means are means of per-run percentiles. The two pairs span separate execution epochs under the same direct-Wi-Fi cohort. No statistical significance is inferred.

| Metric | M1 | M2 | Change |
|---|---:|---:|---:|
| Offered/s | 10.000 | 10.000 | +0.00% |
| Confirmed/s (fixed window) | 8.575 | 9.233 | +7.68% |
| Stored/s (fixed window) | 8.583 | 9.225 | +7.48% |
| Offer-cohort stored/s during offer | 8.183 | 9.017 | +10.18% |
| Peak sampled Outbox pending | 107.000 | 57.000 | -46.73% |
| Offer pending growth | 83.500 | 44.500 | -46.71% |
| Drain (s) | 16.151 | 11.607 | -28.13% |
| Pi peak cgroup memory (MiB) | 26.025 | 27.193 | +4.49% |
| Ingress p50 (ms) | 0.740 | 0.753 | +1.71% |
| Ingress p95 (ms) | 102.592 | 177.803 | +73.31% |
| Ingress p99 (ms) | 480.274 | 390.862 | -18.62% |
| Commit to first send p50 (ms) | 7904.685 | 3566.363 | -54.88% |
| Commit to first send p95 (ms) | 12155.527 | 5956.733 | -51.00% |
| Commit to first send p99 (ms) | 12463.345 | 5980.947 | -52.01% |
| PUBACK p95 (ms) | 36.617 | 95.700 | +161.35% |
| Pi sampled CPU (s) | 8.970 | 9.670 | +7.80% |
| Ubuntu sampled CPU (s) | 2.435 | 3.640 | +49.49% |

M2 improved service rate and reduced durable waiting and backlog in both target pairs. Ingress p95 and PUBACK p95 increased, as did CPU and memory utilization. Variable ACK/WLAN conditions and the synchronous admission owner limit causal interpretation of those trade-offs. Both variants eventually persisted all offered records. No measured M2 spacing violations occurred.

## Recovery and historical pending disposition

- Outage passed with a 31.45-second isolated broker outage, 3 durable pending before fault and 151 before reconnection. All 350 source messages were accepted, confirmed and typed persisted, with zero final pending. Drain took 34.62 seconds.
- Restart passed with a 30.99-second isolated broker outage and a 7.73-second controlled stop-to-start interval. The 160 pending rows matched exactly before shutdown, after shutdown and before recovery. All 160 were confirmed by a different Gateway process. All 350 source records were accepted, typed persisted and reconciled, with zero final pending. Drain took 20.13 seconds.
- The original 72-row SQLite backup was verified against SHA-256 `d590d87f1aba74b8d41bb98bd540f8307b792ac13f5c237b35fdd0244c65ecf7` and integrity `ok`. A copy was restored into a fresh isolated M2 run using fresh credentials and the same original outbox payload bytes. Its Consumer was ready before the Gateway started. The historical runtime directories had disappeared during the intervening reboot, so the destination was a new isolated Inbox/Influx bucket; the previous sink evidence and original SQLite backup remain preserved. The query used the original historical timestamps. The exact 72 UUIDs were confirmed, cleaned up, committed to the Inbox, written to Influx and marked delivered, with verified matching original digest and typed fields, zero missing, duplicates or pending. The 72 UUIDs and original 558 delivered UUIDs are disjoint. The original backup checksum was unchanged after recovery. Evidence is in `evidence/pending-recovery`.

## Production and network

The earlier episode had real production telemetry interruption and two aborted runs. In this session there was an M2 B two-consecutive-probe ICMP warning while application health remained ready, and two such warnings in the second read-only qualification. No new SSH interruption stopped a workload. The independent production watcher recorded 104/104 healthy samples across the physical and separate pending-recovery epochs, with maximum intra-epoch gap 5.303 seconds. Both five-minute qualifying epochs separately recorded 59/59 healthy samples. The historical guard failure remains documented. All isolated service units, publishers, monitors, captures and listeners were stopped and the isolated Compose services stopped. Postflight passed with 7 fresh physical UUIDs reconciled end to end. Production Gateway counters rose from 109 accepted/109 confirmed to 235/235, with zero forward failures/retries and zero pending at both observations. Production Inbox integrity was `ok` with zero pending, and all four Server containers remained healthy. Production config/service hashes, Pi service PID/invocation, Ubuntu boot and container identities matched preflight. No production config, network or security setting was changed.

## Acceptance and milestone disposition

| Requirement | Result |
|---|---|
| Candidate implementation, explicit selection, default compatibility and automated verification | PASS (326 prior automated tests) |
| Source/runtime provenance | PASS for all eight accepted rows |
| Matched low and both target pairs | PASS |
| Consistent target improvement | PASS in both target pairs |
| Accepted delivery, UUID/digest and typed storage integrity | PASS for 4,000 accepted-campaign records plus 630 historical accepts |
| Zero final pending in accepted runs; historical obligation disposition | PASS, 72 recovered and original snapshot preserved |
| Controlled M2 outage and restart | PASS |
| Current production health, cleanup and resumed physical-epoch guard | PASS |
| Original continuous production health across all historical attempts | FAIL (previous physical write deadline breach) |

**M12 PARTIAL under the original mandatory acceptance criteria.** The resumed experiment program is fully verified, including the final paired M1/M2 comparison and recovery. There is no remaining unexecuted experiment or unresolved accepted message. Original continuous production health cannot be verified retroactively. This historical failed criterion prevents unconditional milestone acceptance. The final results are technically available for review and handover, with M13 held pending milestone acceptance. No M13 work, production deployment, source change, push or merge occurred.

See `results.json`, `experiment-matrix.json`, `source-provenance.json`, `candidate.diff`, original and current raw evidence, and `SHA256SUMS`. The shareable archive follows the established sanitized ZIP convention. Private SQLite and packet captures are retained locally with hashes but excluded from the ZIP.
