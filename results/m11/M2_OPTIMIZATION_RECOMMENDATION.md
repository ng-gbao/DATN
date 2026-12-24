# M2 recommendation for research approval

Retain M1 and run a focused diagnostic before selecting M2. The available evidence does not justify changing worker ownership or persistence policy.

**Confidence.** Limited for M2. A tail observation or queue rise alone cannot establish that a code change will improve the physical workload.

The amended 10/s two-device pair recorded zero quota rejects. M1 commit-to-first-send p95 was 42,099 ms, versus 20,211 ms for M0. M1 ingress p95 was 158.4 ms, with 305 of 1,800 waits overlapping forwarding work (88.5% of summed queue residence); M0 ingress p95 was 6.4 ms. M1 PUBACK p95 was 40.8 ms and M0 14.9 ms. M1 Pi measured CPU was 30.18 s and peak cgroup memory 35.69 MiB, versus 20.77 s and 31.17 MiB for M0. Ubuntu CPU was 13.12 s versus 10.92 s. M1 saved 28.8% IP bytes while its measured service latency and backlog increased. These observations support investigating forwarding scheduling and admission contention. They do not establish CPU, memory, radio or SD-card saturation. The 10/s configuration ceiling bounds service, while actual throughput falls below it in this workload. One comparable pair is insufficient to attribute improvement to an M2 redesign.

| Candidate | Evidence and priority | Tradeoffs and verification |
|---|---|---|
| Reduce admission blocking during forwarding | 8 M1 runs had observed forward/queue overlap. 1 pressure cases met the diagnostic p95 and overlap threshold. | Any later design must maintain durable FIFO, backpressure, occurrence identity and recovery. Compare overlap, queue tails, CPU and storage integrity in paired trials. |
| Reduce application metadata | The payload and IP totals are measured separately. M0 raw envelope cost is not evidence that M1 can remove contract fields. Lower priority absent demonstrated M1 budget pressure attributable to metadata. | Preserve the canonical contract, correlation and data quality. Quantify equivalent packet and stored-record metrics before changing encoding. |
| Time-bounded batch commit | SQLite duration is observed but device-level transaction overhead is unresolved. Lower priority. | Batching changes scheduling and acceptance latency and may change failure exposure. Require equivalent crash, restart and commit-boundary tests. |

No M2 implementation, tuning or benchmark was performed. Coordinator approval is required before any later implementation.
