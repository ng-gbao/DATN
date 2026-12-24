# M1 bottleneck diagnosis

Stage metrics identify each run and cohort, in milliseconds on the Pi monotonic clock. They describe per-run p95 values. Percentiles cannot be summed.

| Workload / cohort | Rep | Ingress p95 | Validation p95 | Outbox commit p95 | Commit→first send p95 | PUBACK p95 | Cleanup p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| clean / historical-direct-ssh | 1 | 0.82 | 9.78 | 5.19 | 1.49 | 21.92 | 1.44 |
| clean / historical-direct-ssh | 2 | 0.94 | 9.65 | 5.35 | 1.53 | 17.61 | 1.46 |
| clean / historical-direct-ssh | 3 | 0.81 | 9.69 | 5.34 | 1.52 | 34.93 | 1.45 |
| mixed / historical-direct-ssh | 1 | 0.83 | 9.76 | 5.40 | 1.47 | 23.36 | 1.45 |
| mixed / historical-direct-ssh | 2 | 0.82 | 9.78 | 5.40 | 1.52 | 20.76 | 1.44 |
| mixed / historical-direct-ssh | 3 | 0.98 | 9.66 | 5.36 | 1.53 | 86.15 | 1.47 |
| noisy / historical-direct-ssh | 1 | 0.86 | 9.58 | 5.15 | 1.49 | 45.63 | 1.47 |
| noisy / historical-direct-ssh | 2 | 0.81 | 9.56 | 5.19 | 1.47 | 26.77 | 1.47 |
| noisy / direct-wifi-powersave-off | 3 | 0.84 | 9.74 | 5.40 | 1.47 | 16.39 | 1.49 |
| sweep-0.1 / historical-direct-ssh | 1 | 0.81 | 9.74 | 4.98 | 1.51 | 9.24 | 1.48 |
| sweep-1 / historical-direct-ssh | 1 | 0.92 | 9.61 | 5.32 | 1.68 | 24.92 | 1.44 |
| sweep-3 / historical-direct-ssh | 1 | 1.02 | 9.71 | 5.35 | 1.52 | 22.98 | 1.44 |
| sweep-5 / historical-direct-ssh | 1 | 0.97 | 9.74 | 5.33 | 1.74 | 32.10 | 1.45 |
| sweep-8 / direct-wifi-powersave-off | 1 | 0.91 | 9.63 | 5.40 | 1.59 | 13.05 | 1.45 |
| sweep-12 / direct-wifi-powersave-off | 1 | 0.92 | 9.63 | 5.47 | 1.57 | 14.62 | 1.46 |
| sweep-two / direct-wifi-powersave-off-icmp5 | 1 | 158.42 | 8.49 | 4.78 | 42,098.70 | 40.80 | 1.62 |
| burst / historical-direct-ssh | 1 | 1.50 | 9.66 | 5.19 | 1.68 | 23.11 | 1.46 |
| outage / historical-direct-ssh | 1 | 0.82 | 9.64 | 5.23 | 23,145.68 | 44.69 | 1.49 |
| restart / historical-direct-ssh | 1 | 0.83 | 9.58 | 5.26 | 28,126.99 | 44.38 | 1.49 |

Forwarding overlapped ingress wait in 8 measured M1 runs. The trace pairs admission and dequeue to uplink/cleanup intervals from the single worker. A packet that arrives during those intervals cannot be processed until the worker returns. A sampled pending peak can also include scheduled pacing or disconnected flow. The stage overlap identifies scheduling contention within measured runs, and does not establish storage medium saturation.

2 completed M1 sweep runs recorded quota rejects. Those rejections demonstrate the configured policy under the offered schedule. They do not establish a CPU or hardware ceiling. SQLite commit durations include SQLite, journaling and storage behavior and cannot independently identify the SD card as a bottleneck. Link retransmission observations and PUBACK wait document the network component without treating MQTT confirmation as database persistence.

All seven pairs achieved their frozen offered rates. The historical 0.1–3/s pairs stored at offered rate, while 5/s M0 rejected two records and M1 stored all 900. In the power-saving-OFF cohort, 8/s and 12/s M1 each accepted and stored 5/s with 540 and 1,260 quota rejects. M0 forwarded all raw occurrences. At 12/s it peaked at 705 pending, stored about 5/s during offer and ultimately stored 1,184 measurement records after drain, with 976 quota rejects. Processing-time quota decisions shift as the raw spool drains. The frozen quota is 5/s/device with burst allowance 10, and the forwarding ceiling is 10/s. The two-device amended cohort offered 10/s, with both models ultimately storing all 1,800 measurement records. M1 accepted 10/s and stored 8.33/s during offer, while M0 accepted and stored 9.18/s during offer. Their peak pending counts were 391 and 195. Both drained completely. The observed fixed-window deficit and backlog demonstrate a service constraint under the tested schedules. Quota, configured forwarding pacing, worker work and network timing jointly constrain these observations. Hardware saturation cannot be isolated from them. A unified service curve requires comparable cohort conditions.

The amended 10/s two-device pair recorded zero quota rejects. M1 commit-to-first-send p95 was 42,099 ms, versus 20,211 ms for M0. M1 ingress p95 was 158.4 ms, with 305 of 1,800 waits overlapping forwarding work (88.5% of summed queue residence); M0 ingress p95 was 6.4 ms. M1 PUBACK p95 was 40.8 ms and M0 14.9 ms. M1 Pi measured CPU was 30.18 s and peak cgroup memory 35.69 MiB, versus 20.77 s and 31.17 MiB for M0. Ubuntu CPU was 13.12 s versus 10.92 s. M1 saved 28.8% IP bytes while its measured service latency and backlog increased. These observations support investigating forwarding scheduling and admission contention. They do not establish CPU, memory, radio or SD-card saturation. The 10/s configuration ceiling bounds service, while actual throughput falls below it in this workload. One comparable pair is insufficient to attribute improvement to an M2 redesign.

Retain M1 and run a focused diagnostic before selecting M2. The available evidence does not justify changing worker ownership or persistence policy.
