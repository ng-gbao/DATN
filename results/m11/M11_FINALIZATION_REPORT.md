# M11 finalization

**PARTIAL.** 8/13 gates passed. The final dataset verifies 48 of 48 frozen entries and retains 61 execution attempts.

Qualified commit `aac682a938754192555fa98529134c3acde5d1a5` and tree `acdb35d693632a59a301fe886b4d1654da17b085`. The original report and ZIP remain unchanged. The final archive destination is `~/DATN-integration/Gateway/.local/reports/m11-finalization-20261217T180004Z.zip`.

## Campaign and evidence

| Original planned entries | Verified entries | Attempts | Aborted | Censored | Recovered | Replacement | Unexecuted |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 48 | 48 | 61 | 11 | 0 | 6 | 13 | 0 |

The original Ubuntu audit journal records interactive sudo poweroff at 10:33 UTC followed by the guest power-off. A second power-off on 18 December interrupted the Noisy M0 checkpoint. Historical Pi boot and PID differences and the production link interruption are retained. The recovery qualification records current boot, process and container identities, compares persistent identities and reconciles a fresh physical cohort. Current five-minute qualification passed: True. Final campaign recovery safety requirements satisfied: True. Historical event evidence remains available in the original and pre-resume archives.

## RQ1. Composition comparisons

| Scenario | Rep | M0 measured IPv4 bytes | M1 measured IPv4 bytes | M0 valid stored | M1 valid stored |
|---|---:|---:|---:|---:|---:|
| clean | 1 | 434,864 | 346,270 | 360 | 360 |
| clean | 2 | 422,826 | 349,044 | 360 | 360 |
| clean | 3 | 428,186 | 352,070 | 360 | 360 |
| mixed | 1 | 482,939 | 262,844 | 270 | 270 |
| mixed | 2 | 401,410 | 260,054 | 270 | 270 |
| mixed | 3 | 413,195 | 273,524 | 270 | 270 |
| noisy | 1 | 377,771 | 172,664 | 180 | 180 |
| noisy | 2 | 380,011 | 177,988 | 180 | 180 |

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


## RQ2. Diagnosis

Sweep pairs verified 7/7 across three cohorts. Queue residence overlapped a forwarding or cleanup interval in 8 M1 runs. The separate stage table identifies the affected runs. Per-device quota and forwarding ceilings constrain observations of hardware service capacity.

All seven pairs achieved their frozen offered rates. The historical 0.1–3/s pairs stored at offered rate, while 5/s M0 rejected two records and M1 stored all 900. In the power-saving-OFF cohort, 8/s and 12/s M1 each accepted and stored 5/s with 540 and 1,260 quota rejects. M0 forwarded all raw occurrences. At 12/s it peaked at 705 pending, stored about 5/s during offer and ultimately stored 1,184 measurement records after drain, with 976 quota rejects. Processing-time quota decisions shift as the raw spool drains. The frozen quota is 5/s/device with burst allowance 10, and the forwarding ceiling is 10/s. The two-device amended cohort offered 10/s, with both models ultimately storing all 1,800 measurement records. M1 accepted 10/s and stored 8.33/s during offer, while M0 accepted and stored 9.18/s during offer. Their peak pending counts were 391 and 195. Both drained completely. The observed fixed-window deficit and backlog demonstrate a service constraint under the tested schedules. Quota, configured forwarding pacing, worker work and network timing jointly constrain these observations. Hardware saturation cannot be isolated from them. A unified service curve requires comparable cohort conditions.

The amended 10/s two-device pair recorded zero quota rejects. M1 commit-to-first-send p95 was 42,099 ms, versus 20,211 ms for M0. M1 ingress p95 was 158.4 ms, with 305 of 1,800 waits overlapping forwarding work (88.5% of summed queue residence); M0 ingress p95 was 6.4 ms. M1 PUBACK p95 was 40.8 ms and M0 14.9 ms. M1 Pi measured CPU was 30.18 s and peak cgroup memory 35.69 MiB, versus 20.77 s and 31.17 MiB for M0. Ubuntu CPU was 13.12 s versus 10.92 s. M1 saved 28.8% IP bytes while its measured service latency and backlog increased. These observations support investigating forwarding scheduling and admission contention. They do not establish CPU, memory, radio or SD-card saturation. The 10/s configuration ceiling bounds service, while actual throughput falls below it in this workload. One comparable pair is insufficient to attribute improvement to an M2 redesign.

Retain M1 and run a focused diagnostic before selecting M2. The available evidence does not justify changing worker ownership or persistence policy.

## Trace-on/off calibration

| Rep | Trace enabled | Pi CPU seconds | Ubuntu CPU seconds | Stored | Measured IPv4 bytes |
|---|---:|---:|---:|---:|---:|
| 1 | 1 | 0.97 | 0.42 | 52 | 79,880 |
| 1 | 0 | 0.64 | 0.44 | 52 | 79,264 |
| 2 | 0 | 0.76 | 0.45 | 53 | 76,656 |
| 2 | 1 | 0.72 | 0.75 | 53 | 81,792 |

Trace-on minus trace-off Pi CPU differences were +0.33 s and −0.04 s across the two matched repetitions. Ubuntu differences were −0.02 s and +0.30 s. IPv4 differences were +616 B and +5,136 B. Both pairs stored identical valid counts within repetition. These four measurements have limited replication and variable overhead. Trace-off stages are unavailable. No correction factor is applied.

## Production checks

| Check | Result |
|---|---|
| qualified baseline | True |
| protected identities | True |
| original runtime continuity | False |
| durable identities unchanged | True |
| recovered runtime continuity | True |
| recovery qualified | True |
| historical production monitor | False |
| production after | True |
| firewall persistence | True |
| cleanup | True |
| production link interruption | True |
| production monitor | True |
| production monitor samples | 2400 |
| physically reconciled | 6 |

## Limitations

- Verified run cohorts: direct-wifi-powersave-off: 5, direct-wifi-powersave-off-icmp5: 2, historical-direct-ssh: 41. New-cohort power saving differs from the historical configuration; management path selection is recorded. Paired differences exclude cross-cohort pairs; cohort equivalence has not been established. Individual new-cohort measurements remain in the CSV and JSON results. The execution_epoch field identifies the final continuation separately from prior direct-Wi-Fi runs.
- Historical G10 failure: 102 accepted UUIDs were committed to the interrupted experiment Outbox but never forwarded in the retained trace. The volatile Pi database is unavailable; the final disposition remains unresolved. See the attempt-local g10-reconciliation.json.
- A historical Noisy repetition 3 M1 attempt aborted at 2 messages/s/device following a stale Pi monitor and SSH timeouts. Its original evidence is retained.
- Latest continuation: VERIFIED. Both two-device executions passed independent checks under the five-miss amendment.
- The original interrupted Noisy M1 remains aborted. Its replacement and retained M0 run use the same frozen schedule but ran on different boots.
- The physical Node’s exact publish-to-InfluxDB latency is unavailable. Encrypted MQTT control and TLS overhead remain unresolved at the chosen capture boundary.
- The experiments use one Pi and one VMware guest. Reported queueing and latency differences describe this testbed and measured workloads.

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
