# Compatibility and migration

The [specification](README.md) and [registry](measurements.json) define the target.
This document records the baseline distinction and rollout constraints.

## Compatibility matrix

Acceptance means correct envelope/topic/permissions and fresh time at Gateway.
Server reception additionally requires the flat six-field forwarded object.

| Scenario | Current contract | Target contract |
| --- | --- | --- |
| Legacy node_01 BME280 | Accepted | Must remain accepted |
| Legacy node_02 ENS160 | Accepted | Must remain accepted |
| Combined node_01 sensors | Rejected | Accepted after 04.2 implementation |
| AHT2x telemetry on node_01 | Unsupported/rejected | Accepted after implementation |
| INA219 telemetry on node_01 | Unsupported/rejected | Accepted after implementation |
| ENS160-only subset on node_01 | Global schema accepts names; device whitelist rejects | Accepted after implementation |
| Extended diagnostics on node_01 | Unsupported/rejected | Accepted after implementation |
| Anchored diagnostics-only node_01 packet | Unsupported/rejected | Accepted after implementation |
| Environmental fields on node_02 | Rejected | Still rejected; profile unchanged |
| Unknown measurement | Rejected | Must remain rejected |
| Null/string/boolean/nested measurement | Rejected | Must remain rejected |
| Fractional gas value, e.g. AQI 2.5 | Rejected | Must remain rejected |
| Integer-valued gas number, e.g. 2.0 | Accepted for node_02 | Remains accepted for either authorized device |
| Whole-second/arbitrary-fraction legacy source time | Accepted | Remains accepted by readers; new publishers emit three digits |
| Non-millisecond processed_at | Rejected | Still rejected |
| Uppercase UUIDv4 | Accepted; dedup key lowercased | Still accepted; producers emit lowercase |
| Unknown device, including node_03 | Rejected | Still rejected until explicit registration |
| Duplicate keys / nonfinite constants | Rejected | Still rejected |
| UTF-16 source JSON bytes | Accepted by Gateway bytes parser | Nonconforming; strict UTF-8 rejection requires implementation |
| Node QoS 0 / retained publication | Not fully excluded by local ingress | Nonconforming; admission/broker enforcement still required |

Mixed fixtures intentionally fail the unmodified baseline. Do not weaken
runtime validators to make documentation fixtures pass during 04.1.

## Preserved behavior

- Topics, four/six-field envelopes and nonempty partial measurement objects.
- All six legacy field names, meanings, bounds and storage types.
- Existing node_02 permissions and exact local broker ACLs.
- Source UTC acceptance, UUID case compatibility and Gateway metadata generation.
- 120-second past / 30-second future window; per-device 5/s, burst 10.
- Case-normalized replay identity, persistent replay TTL and pending protection.
- Atomic Gateway replay/outbox insertion; paced FIFO retry and PUBACK cleanup.
- Server durable inbox, manual acknowledgment and first-payload-wins deduplication.
- Existing telemetry bucket/measurement, tags, metadata strings and source event time.

Numeric types MUST be field-based, even if adding a future device. node_01 gains
gas integer fields without changing node_02 gas integer history. AHT2x and
INA219 fields are new float field names. No destructive DB migration is needed.

## Additive decisions requiring implementation/review

1. node_01 gains the complete registry; node_02 remains its legacy gas profile.
2. New calibration bounds, default 0.1-ohm rail assumptions and 6000/2000-ms age
   budgets are explicit engineering policy, not prior sensor guarantees.
3. Extended flags/codes and contradictory-state rejection are new optional
   assertions. Missing flags remain unknown so legacy payloads stay valid.
4. Diagnostics-only requires a fresh status anchor. Offsets/ages alone do not
   establish a valid snapshot.
5. Strict UTF-8 ingress and input-QoS/retain enforcement are current gaps.
   Schema acceptance alone does not complete transport qualification.

This is review-ready policy awaiting PR approval. Hardware calibration, shunt
configuration and measured scheduling/clock behavior still need validation.
An inability to meet these new publisher policies must be resolved explicitly,
not by quietly extending ranges in one component.

## Migration sequence

1. Review/approve the 04.1 specification, registry and fixtures.
2. Implement Server field-based validation/storage support and test legacy inputs.
3. Implement Gateway schema/profile and target validation extensions.
4. Verify legacy, Core and Extended cases and actual types in an isolated stack.
5. Enable Windows ESP32-C3 MQTT publishing after assigning the physical identity
   and preparing authenticated network/time access.
6. Extend Grafana device selection, fields and health panels.

Deploy Server support before a Gateway can forward newly permitted packets.
Otherwise the upstream broker can PUBACK a packet the old Server consumer then
rejects and acknowledges, and the Gateway can already have cleared its outbox.
Producer rollout must wait until both validation paths support its field set.

Do not delete/reset/replace the Gateway replay/outbox DB, Server inbox, broker
persistence, Docker volumes or Influx history. Existing SQLite rows contain
serialized payloads/lines; leave them intact. Preserve current field types
rather than rewriting old points. A previously quarantined record or accidentally
written conflicting field type would need a separately reviewed repair; it is
not repaired by this documentation.

## Negative tests that must change in 04.2

These files remain untouched in 04.1:

| File and symbol | Baseline assumption | Required replacement |
| --- | --- | --- |
| [Gateway/scripts/node.py](../../../Gateway/scripts/node.py): `payload(..., scenario="sensor")` | node_01 AQI is a forbidden sensor field | Use node_02 environmental field for profile rejection, or generate from profile differences |
| [test_acceptance.py](../../../Gateway/tests/integration/test_acceptance.py): `test_rejected` / AT11 | That generator causes `SENSOR_FIELDS_NOT_ALLOWED` | Keep reason assertion with a genuinely forbidden registered field/device pair |
| [test_core.py](../../../Server/tests/test_core.py): `test_invalid_contract` | `{"aqi":2}` is invalid for node_01 | Move this negative case to node_02 temperature; add positive node_01 gas coverage |
| Gateway stress/mocks and Server type tests | Devices implicitly identify sensor type | Keep seeded legacy modes and assert per-field types on both identities |

Do not remove negative coverage or alter replay/durable tests merely to get
green results. The proposed mixed packets must be positively tested, while
unknown fields, bad types and unauthorized profile fields remain negative cases.

## Capacity and deferred deployment

Keep the current message-ID tag for same-time message identity and deterministic
retry writes. Its cardinality and delivered-inbox retention are future capacity
work, not a reason to change storage identity during 04.2.

Local broker LAN exposure, VMware mode/firewalls, Pi AP+STA, real credentials,
certificate SANs, time-source provisioning, Node queue policy, and hardware
power/calibration evidence remain later deployment/firmware tasks. No new
application ACK protocol is part of this contract.
