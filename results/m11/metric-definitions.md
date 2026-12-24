# Measurement definitions

The source attempt ledger is the offered-occurrence count. Broker-confirmed attempts match MQTT packet IDs on the publisher session. The fixture oracle identifies structurally valid independent source input and does not override real processing-time quota, replay or freshness decisions.

| Metric | Definition and window |
|---|---|
| Offered throughput | Publisher attempts in the offer phase divided by actual scheduled offer seconds. Scheduler delay is measured against absolute monotonic slots. |
| Broker-confirmed rate | Matched confirmations for offer attempts divided by offer seconds. |
| Gateway receive count | Gateway observations attributable to the offer cohort via raw digest group and phase. Identical digests crossing phases remain unresolved. |
| Application acceptance throughput | Accepted decisions whose event times fall in the offer window divided by those seconds. Warm-up carryover can differ from offer-cohort acceptance. |
| Valid acceptance ratio | Accepted structurally valid offer UUIDs divided by intended valid offer UUIDs. |
| Invalid acceptance count | Accepted decisions outside the complete valid-UUID oracle. Application replay and transport retransmissions are distinct. |
| Unique stored / intended valid | Reconciled unique Influx offer UUIDs divided by valid offer UUIDs. |
| Delivered / application accepted | Stored offer UUIDs intersecting the accepted cohort divided by attributed accepted occurrences. |
| Offered delivery ratio | Unique offer records persisted divided by all offered occurrences. |
| Stored goodput | Validated point write successes inside the fixed offer window divided by offer seconds. Late drain appears in complete cohort delivery. |
| Actual IP bytes | Directional original IPv4 lengths at Pi wlan0. Offer total includes its outage subphase if present. |
| IP bytes per occurrence / unique stored | Offer-window IP bytes divided by offered occurrences or unique records attributed to the offer cohort. |
| Application and MQTT bytes | Raw source bytes and actual frame lengths. MQTT QoS 1 PUBLISH reconstruction models one frame per unique digest and excludes encrypted control packets and retries. |
| Latency | Monotonic same-host durations, UTC for cross-host with paired Chrony bounds. Identical repeated source-digest groups are excluded from affected latency joins. |
| CPU utilization and efficiency | User + system tick delta divided by clock ticks per second. One-core percent is 100 × CPU seconds / sampled elapsed seconds. Normalize compatible cohort CPU scope by unique stored records. |
| Memory and storage | Per-PID RSS and cgroup memory are separate. Pending row and byte peaks, DB and WAL are sampled or traced. Peaks are observed maxima. |
| Recovery | Outage command end is the timestamp after broker start returns. First and last affected cleanup are relative to that point for joined affected sources. Stable zero pending is checked separately. |

Unavailable values and zero denominators are N/A. Capture does not measure Wi-Fi airtime or exact TLS overhead. Cohort deliveries including drain are not sustained throughput. Partial or aborted runs retain their accounting and are excluded from full-window paired summaries.

## Continuation verification

- The planned entry is the analysis unit for one run. Each execution attempt retains an independent run ID. A verified replacement contributes once to its paired repetition.
- Fixed-window throughput counts attempts, application accept events or successful Influx writes inside the scheduled offer boundary, divided by actual offer seconds. Durable delivery counts the offered cohort after drain. Warm-up remains part of initialized application state and is excluded from offer-cohort delivery.
- Structurally valid offered occurrences are fixture-oracle occurrences eligible for schema and permissions, before operational freshness, quota, and replay. Invalid stored records are typed sink identities outside the fixture oracle. Delivery ratio uses application accepts as the denominator. Zero denominators remain N/A.
- Offer IP bytes sum original IPv4 lengths observed in both directions at the Pi during the offer window, including applicable outage and reconnect packets. Cohort capture totals cover all captured phases from capture start to shutdown. Reconstructed MQTT publish sizes and application bytes are nested measurements. Encrypted control and TLS decomposition remain unavailable.
- CPU seconds use process user and system tick deltas divided by the host reported clock tick rate. One-core utilization divides by elapsed monotonic seconds and multiplies by 100. CPU seconds per unique stored record uses the matching measured cohort and window. Cgroup memory peak and process RSS stay separate.
- Cross-host uncertainty adds the two host bounds for each Chrony observation, and takes the maximum of before, during and after. Pairwise differences use a sum of the two run bounds. Negative differences indicate lower M1 latency. Missing evidence yields N/A.
- Reconnect timing begins at isolated broker availability. First recovered delivery and final affected cleanup are distinct milestones. The dose of buffering is measured as retained M0 transport rows or M1 accepted application rows.
