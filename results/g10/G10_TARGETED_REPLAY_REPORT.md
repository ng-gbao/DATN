# G10.4 Targeted Replay and Reliability Verification

**PASS — new isolated replay. Historical G10 remains FAIL.**

The single replay `m10-m11-g10-161506-01-a1` ran on 20 December 2026 against the pinned M11 M1 environment at commit `aac682a938754192555fa98529134c3acde5d1a5`. The historical run `m10-m11-180004-35-a1` admitted 1,492 messages, of which 1,390 were reconciled and 102 remain historically unreconciled. Historical delivery of those 102 UUIDs remains unknown. This new run establishes successful delivery under the measured replay conditions only. It does not resolve the historical delivery uncertainty or reproduce the original interruption.

## Preflight and configuration

- Ubuntu `<LAN-address>` and Pi `<LAN-address>` passed bidirectional LAN probes and authenticated pinned SSH. Pi WLAN power saving was off. The ESP32-C3 was authenticated and associated on Pi `wlan1` at `<LAN-address>`; the production MQTT observation confirmed physical telemetry. Ubuntu enumerated `/dev/ttyUSB0` via its USB serial symlink without opening or resetting it.
- Docker and all four production containers were healthy. Production Gateway and Server reconciled seven fresh physical records with typed InfluxDB contents and zero pending. Experimental listeners were free and no competing running experiment was observed. The controller acquired the existing exclusive physical-runner lock.
- The exact historical source rows and original SHA-256 digests were independently verified. The copied publisher retained UUIDs, identities, measurements and order and replaced only the timestamp at publication. Both payload digests are recorded per UUID in `reconciliation.json` and `publisher.jsonl`.
- Two authenticated logical devices, 51 messages each, scheduled 5 messages/s/device with 0.2-second per-device intervals and interleaved 0.1-second slots, for a 10.2-second offer. MQTT QoS 1, non-retained. No warm-up messages were published. Fresh isolated Gateway SQLite, Consumer Inbox and InfluxDB state were provisioned using the existing M11 deployment tools. Freshness, validation, quota, replay cache, TLS, ACLs, controller lease and existing safety guards remained active. The run used a five-second idle and a maximum 300-second drain.

## Independent reconciliation

| Stage | Unique records |
|---|---:|
| Historical source / replay attempts | 102 / 102 |
| Successful publish returns / PUBACKs | 102 / 102 |
| Gateway accepted / durable outbox commits | 102 / 102 |
| Forward confirmations / durable cleanup | 102 / 102 |
| Consumer commits / Inbox delivered commits | 102 / 102 |
| Delivered Inbox rows / typed InfluxDB records | 102 / 102 |
| Missing / duplicate / mismatched application records | 0 / 0 / 0 |
| Final Gateway pending / Inbox pending | 0 / 0 |

Drain settled after 11.08 seconds. SQLite integrity checks passed on both preserved databases. The Gateway replay cache contains the exact 102 device/UUID identities; the Inbox database agrees with its export. Trace capture recorded zero dropped events and zero errors on both sides. All 102 replay payloads passed timestamp-only byte comparison, digest verification, chronological order, and measurement/type checks. The source rate matched the planned cadence (maximum publication schedule lag 2.17 ms).

## Production coexistence and completion

Eleven independent production Server health samples were healthy with a maximum gap of 7.00 seconds. Thirty-two Pi monitor samples reported production ready; 30/32 WLAN probes succeeded, with two isolated misses and no consecutive-failure safety violation. Pi memory availability remained at least 250,668 KiB and temperature at most 40.78°C. Postflight again reconciled seven fresh physical messages through Gateway, Consumer, delivered Inbox and typed InfluxDB with both pending counts zero. Production containers remained healthy. The isolated Pi service and all three isolated Docker services stopped, and experiment listener ports were released. The isolated stopped containers and database evidence were retained for inspection. No retry was performed.

## Evidence

- `replay-source.jsonl` and `reconciliation.json` contain the historical cohort, independent stage counts, integrity results, and original/replay payload digests.
- `evidence/preflight/`, `evidence/postflight/` and `evidence/production-watch-continuation.jsonl` contain read-only production observations and reconciliation evidence.
- `evidence/replay-attempt-01/` contains execution status, source/PUBACK logs, Gateway and Server traces, SQLite backups, Inbox export, typed InfluxDB CSV, clocks, resource samples, capture and checksums.
- `tools/` contains the copied M11 harness and replay-specific publisher, single-run controller and independent reconciler. `SHA256SUMS` covers the replay artifacts.

Historical M11 evidence and scripts remain preserved. No production configuration, tracked source, M2 implementation or G12 work was changed, and no push or merge was performed.
