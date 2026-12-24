# M2 optimization proposal — approval required

## Proposed scope

Change the forwarding pacing reference from the completion of a synchronous publish to its attempt start, while keeping the configured 10 sends/s ceiling. The G12 source and controlled measurements identify the existing `PacedDelivery.drain()` post-PUBACK delay as the dominant M1 throughput constraint. The target 10/s run delivered at 8.45 confirmations/s while backlogged. The measured cycle comprised 100 ms configured spacing, 17.13 ms mean ACK wait and 1.20 ms other delay. Tightening the cap to 8/s raised the measured median ACK-to-next-send interval by 25.05 ms and reduced throughput to 7.03/s.

The minimum proposed change is within `Gateway/src/gateway/delivery.py`. Use a monotonic start deadline for each actual send attempt. Enforce a minimum 100 ms spacing between attempt starts, with no accumulated credit or catch-up bursts. Continue to wait for the existing QoS 1 confirmation, commit the existing durable cleanup, and only then advance the FIFO. On timeout or disconnect, retain the exact durable head, existing message-info tracking and retry backoff. Preserve the current acknowledgement handling and one SQLite owner. Do not change validation, 5/s/device quota, authentication, TLS, schema, freshness, durable replay/outbox transaction, Consumer processing, Inbox delivery, logging or safety guards.

If `PacedDelivery` remains shared by M0 and M1, isolate the M2 behavior behind an explicit experimental mode for the approved comparison so that baseline M0/M1 semantics remain reproducible. No production deployment is part of this proposal.

## Rationale and limits

With a ready queue, short ACKs may fit within the existing 100 ms start-to-start budget. Long ACK waits and SQLite cleanup still constrain the next attempt. This could reduce the avoidable pacing component while retaining the ceiling. It does not guarantee 10/s, since a long synchronous wait can still delay admission and sending. G12 directly measured 85.8% of target ingress queue residence overlapping forwarding, mostly PUBACK wait. A higher realized cadence could increase ingress contention, so the queue-tail outcome remains unknown. A second-stage nonblocking single-owner state machine could later address that effect if the first approved change proves insufficient. Additional concurrent SQLite owners, unrestricted in-flight sends and weaker durability are unjustified by the current evidence.

## Verification after approval

- Unit-level controllable-clock checks for attempt start separation, short/long ACK, no catch-up, failure retry/backoff, reconnect and pending head preservation; verify that application acceptance and durable cleanup boundaries are intact.
- Reuse frozen M1 low-load and two-device target scenarios in paired isolated M1/M2 runs with the unchanged 10/s ceiling, equivalent offered fixtures and observation windows. Retain the same G12 trace and reconciliation methods, independent production guard and no automatic retries. Measure sustained confirmed/stored throughput, commit-to-send and ingress residence, same-cycle ACK and residual, resource use, backlog and drain.
- Require exact accepted UUID and digest reconciliation through durable commits, Consumer/Inbox and typed InfluxDB, zero final pending and no duplicates or mismatches. Confirm quota, auth/TLS, replay, validation, storage constraints and recovery behavior through bounded outage/restart checks before broader evaluation.
- Approve the change only if it improves sustained target service/backlog and preserves reliability and safe production coexistence, with queue latency and resource tradeoffs explicitly reported. If target ingress blocking worsens materially, investigate a nonblocking single-owner forwarder as a separate approved experiment.

G12 supports proceeding to this limited M2 implementation and test scope only upon user approval. No code for M2 has been written or deployed.
