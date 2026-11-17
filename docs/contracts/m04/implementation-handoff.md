# Milestone 04.2 implementation handoff

Objective: implement the [04.1 target](README.md) in Gateway/Server while
preserving all legacy validation, durable acceptance and storage identity.
Use [measurements.json](measurements.json) as the canonical field/type/profile
registry and [fixtures/index.json](fixtures/index.json) as the acceptance matrix.
Do not treat the documentation verifier as a production validator.

Recommended environment: Ubuntu `/home/shazy/DATN`; next feature branch
`feat/m04-c3-telemetry-contract` after the contract PR is approved and merged.
Windows firmware and physical-network deployment are separate tasks.

## Implementation sequence

1. Resolve technical review feedback on the registry and new policy budgets.
2. Implement Server per-field bounds, integer rules and Influx encoding first.
3. Extend Gateway schema and node_01 permissions; preserve node_02 permissions.
4. Add semantic/encoding checks and parameterized registry/fixture tests.
5. Run unit tests, then isolated broker/storage integration and durable regressions.
6. Prepare an explicit Server-first deployment plan; do not apply it as part of
   source implementation without reviewing the concrete runtime operation.

Both backend readers accept all authorized registered fields. Core/Extended
are producer transmission choices, not a new wire key or two incompatible schemas.
Reuse registry definitions or check generated definitions against it. If a runtime
copy is needed for packaging, generate and verify it; never maintain conflicting
device-specific numeric type tables by hand. Ensure the Server Docker image
includes whichever canonical definitions its implementation consumes.

## File-level changes

| File / symbol | Current behavior | Required modification / fields | Regressions and risk |
| --- | --- | --- | --- |
| [Gateway/config/node_data.schema.json](../../../Gateway/config/node_data.schema.json) | Six global numeric keys; exact source envelope | Add all 30 registry fields, finite bounds/exclusive endpoints/enumerations; preserve the four-field envelope and legacy source precision | Fixture parity, every bound/type/enum, no unknown keys/null/bools/nesting; do not widen legacy pressure |
| [Gateway/config/common.toml](../../../Gateway/config/common.toml): `devices` | node_01 environmental only; node_02 gas only | node_01 all Core+Extended fields; node_02 same three gas fields | Partial/complete mixed positives; node_02 environmental rejection; keep rate/replay/outbox configuration unchanged |
| [Gateway/src/gateway/processing.py](../../../Gateway/src/gateway/processing.py): `Processor.process` | Shape/UUID/field checks; bytes parser accepts additional encodings | Decode strict UTF-8 before parsing; add optional diagnostic contradiction and anchor rules after basic validation | UTF-16 rejection, raw duplicate preservation, flags absent remain valid; retain reason ordering and no DB claim on rejection |
| [Gateway/scripts/node.py](../../../Gateway/scripts/node.py): `payload` | Legacy seeded data; node_01 AQI negative | Preserve deterministic legacy scenarios; add mixed fixtures/mode or profile-aware sensor-negative generation | Fresh timestamps only in future runtime tests; AT11 must still test a real profile violation |
| [Gateway/tests](../../../Gateway/tests/) | Legacy parser/rate/replay/outbox and broker coverage | Add controlled-clock registry/fixture tests and mixed-node integration in isolated runners | Re-run existing atomicity, capacity, retry, case-replay and crash-window checks without resetting live state |
| [Server/server/validation.py](../../../Server/server/validation.py): `RULES/validate` | Device-specific bounds; every node_02 value must be integral | Separate device permissions from name-based field definitions; validate all 30 fields and semantic rules | Integer-valued 2.0 gas valid on both IDs, fractions rejected; physical floats never truncated; exact six metadata keys, old timestamps/UUID case preserved |
| [Server/server/storage.py](../../../Server/server/storage.py): `line_protocol` | Integer encoding if device_id==node_02, float otherwise | Encode each measurement using registry `influx_type` | node_01/node_02 AQI both `2i`; physical values float; source time/tags/string metadata/deterministic line identity unchanged |
| [Server/tests](../../../Server/tests/) | Legacy-only numeric normalization and invalid node_01 AQI case | Parameterize new fields and both device profiles; replace the obsolete negative | Same-time distinct UUIDs, case-insensitive duplicates, first payload wins, ACK-after-inbox, outbox recovery, Influx integer/float types |

If new shared runtime definitions are introduced, also update
[Server/Dockerfile](../../../Server/Dockerfile) or packaging as needed and test
the built image. Avoid importing a repository-relative document path that does
not exist inside the consumer image.

## Exact target validation checklist

- Source four keys; forwarded six keys. No profile/version key.
- Registered topic/device equality and device-profile membership.
- UTF-8, duplicate-key/nonfinite rejection, 2048-byte Node limit.
- Name-based numeric/Influx types and all registry bounds, including exclusive
  INA219 endpoints. `integer` is integer-valued numeric, not only Python `int`.
- Missing flags allowed. Present unavailable/absent/nonzero ENS status/range
  flags must not contradict physical readings.
- Diagnostics-only needs a status anchor; offsets/ages/compensation alone fail.
- Source readers retain whole-second/arbitrary-fraction compatibility; new
  producers use milliseconds. Forward `processed_at` is exactly milliseconds.
- Preserve source UUID text and case-normalized replay/dedup identity.
- Preserve Gateway freshness/rate order and no Server arrival-time freshness rule.

Producer-only obligations must be documented honestly: backend cannot prove
sensor sampling, correct calibration, UTC synchronization or actual sample age
from a physical-only Core packet. Validate age-field bounds when supplied;
the firmware must enforce sampling and synchronization policy.

## Tests to add or update

1. Import/parameterize all 28 catalog cases with a controlled clock. Keep
   test metadata out of wire payloads; never publish fixed fixture dates live.
   The catalog's `current_*` columns describe the pinned 04.1 baseline;
   `--current` intentionally compares that baseline and will no longer pass
   once validators implement the target. New backend tests must use the
   `target` expectations without rewriting the historical columns. The default
   offline bundle checks remain applicable.
2. Each legacy fixture through both real validators; baseline accepted readings
   remain valid, including gas `2.0` and legacy timestamp precision.
3. Full/partial Core, Extended and diagnostics-only node_01 positives. Retain
   node_02 gas permissions and unknown-device rejection.
4. Every field at and beyond both boundaries; fractional integer, bool, string,
   null, unknown key, nested value, enum holes and contradictory diagnostics.
5. Node_01 gas versus node_02 gas line-protocol types; INA219 signed floats.
   Add temporary device-profile test registrations to demonstrate type selection
   does not depend on identity; do not register extra production devices.
6. Isolated Influx writes from multiple IDs produce no type conflict and retain
   event times, separate same-time UUIDs and idempotent duplicate writes.
7. Existing outbox/inbox atomic acceptance, capacity, replay, restart, ambiguous
   PUBACK and ACK-after-inbox tests remain meaningful and pass.
8. Ensure profile-aware negative scenarios replace node_01-AQI rejection in
   `payload(scenario="sensor")`, Gateway AT11 and Server `test_invalid_contract`.

Use the existing isolated [Gateway CI runner](../../../Gateway/scripts/ci-test.py)
and [Server verifier](../../../Server/scripts/verify.py) only in an implementation
task with disposable resources. Installed-service verification scripts restart
the testbed and are not appropriate for this documentation milestone.

## Transport enforcement and operational limitations

The baseline Gateway discards QoS/retain flags and local broker configuration
does not prohibit retained telemetry. These gaps are separate from field-schema
support. Track explicit follow-up admission/broker tests before claiming full
physical transport conformance. Input QoS 0 must not be called reliable QoS 1
simply because forwarding uses QoS 1. Do not modify active broker configuration
as a side effect of the registry implementation.

Do not add a new application receipt channel, change automatic local ACK/session
behavior, rename SQL keys, remove message-ID tags, or rework retry semantics in
the field-extension slice. The documented pre-acceptance loss window remains.

## Definition of Done

- Legacy fixtures valid in both components.
- Combined Core accepted; Extended fields and diagnostics-only rules correct.
- Influx types selected by field across identities; no type-conflict/truncation.
- Negative/unauthorized/unknown/null/type/range/semantic cases rejected.
- Durable forwarding, replay, inbox deduplication and delivery boundaries unchanged.
- Registry/docs/generated definitions agree, with packaging verified.
- Appropriate unit and isolated integration checks pass; no live broker traffic,
  installed-service operations or production state modifications.
- PR describes validation evidence, remaining transport/deployment gaps and
  Server-first rollout. Windows publishing waits for backend readiness.

No database reset, historical rewrite, credential regeneration, network change
or dashboard edit is necessary for the additive field extension.
