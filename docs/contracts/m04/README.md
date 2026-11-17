# Milestone 04.1 MQTT telemetry contract

Status: **approved in PR #9; implemented by Milestone 04.2 backend source**.
See the [implementation report](implementation-report.md) for verification and
rollout boundaries. References to current/baseline behavior below describe the
pinned pre-implementation revision, not a running deployment. The registry's
04.1 status metadata remains a historical contract artifact.
Baseline: `main` at `73b91b39406c071b90faaa06f16e0b619d9679e3`.
Artifact revision: `datn.m04.telemetry / 04.1`. This revision is documentation
metadata, not a new field on the wire.

This specification, [measurement registry](measurements.json), and
[fixture catalog](fixtures/index.json) define one additive contract for Windows
firmware and Ubuntu backend work. The registry is authoritative for field names,
units, numeric types, bounds, and device permissions. The
[manifest JSON Schema](measurements.schema.json) describes the registry artifact,
**not** an active Gateway payload schema. The table below is checked against the
registry by the offline verifier.

Read [compatibility and migration](compatibility.md) before deployment and the
[Milestone 04.2 handoff](implementation-handoff.md) before implementation.
MUST/MUST NOT identify conformance requirements; SHOULD identifies a recommended
producer choice. Nothing here enables the target fields in a running service.

## 1. Verified baseline and source authority

The expected baseline is unchanged. The previous audit text is available in the
conversation, but `milestone4.md` was not present in this checkout during 04.1.
The following source was re-inspected; no earlier runtime observations are
presented as a new runtime test.

| Area | Authoritative implementation and symbols |
| --- | --- |
| Node structures and acquisition | [sensors.h](../../../Node/include/sensors.h), [sensors.cpp](../../../Node/src/sensors.cpp): `Reading`, `readBme`, `readAht`, `finishReading`, `update` |
| Node rail measurements | [power_monitor.h](../../../Node/include/power_monitor.h), [power_monitor.cpp](../../../Node/src/power_monitor.cpp): `Reading`, `fail`, `update` |
| Firmware lifecycle and diagnostics | [main.cpp](../../../Node/src/main.cpp): `setup/loop`; [ota.cpp](../../../Node/src/ota.cpp): `appendSensorStats/appendPowerStats/otaHandle`; [PlatformIO](../../../Node/platformio.ini), [firmware guide](../../../Node/C3_firmware.md), [Node README](../../../Node/README.md) |
| Gateway shape and profiles | [schema](../../../Gateway/config/node_data.schema.json), [common.toml](../../../Gateway/config/common.toml), [local ACL](../../../Gateway/config/local.acl) |
| Gateway validation | [processing.py](../../../Gateway/src/gateway/processing.py): `timestamp_checker`, `Bucket`, `Processor.process` |
| Gateway admission and delivery | [ingress.py](../../../Gateway/src/gateway/ingress.py): `Ingress.put/get`; [outbox.py](../../../Gateway/src/gateway/outbox.py): `accept/acknowledge`; [mqtt.py](../../../Gateway/src/gateway/mqtt.py): `Connection/Forwarder` |
| Server validation and storage | [validation.py](../../../Server/server/validation.py): `RULES/validate`; [storage.py](../../../Server/server/storage.py): `line_protocol/event_ns/Inbox` |
| Server transport and ACK | [consumer.py](../../../Server/server/consumer.py): `on_message/run`; [mqtt.py](../../../Server/server/mqtt.py): `client`; [broker](../../../Server/mosquitto/mosquitto.conf) |
| Tests and dashboards | [Gateway tests](../../../Gateway/tests/), [Server tests](../../../Server/tests/), [dashboard](../../../Server/grafana/dashboards/iot.json) |

The six legacy fields and device split match the audit. A newly confirmed
enforcement gap is that Gateway `json.loads(bytes)` also accepts UTF-16/UTF-32
JSON encodings; it does not currently enforce UTF-8 ingress. The in-memory
verifier explicitly checks UTF-16 acceptance at the baseline. The Server
explicitly decodes UTF-8. Target UTF-8 enforcement must therefore be implemented,
not inferred from the existing parser.

## 2. Topics, transport, and current enforcement

| Property | Target requirement | Baseline enforcement |
| --- | --- | --- |
| Protocol | MQTT 3.1.1 | Gateway and Server clients select `MQTTv311`; Node has no MQTT client |
| Source topic | `node/<device_id>/data` | Gateway exact match plus broker ACL |
| Forward topic | `gateway/forward` | Configured Gateway publication; exact Server subscription/check |
| Node publish QoS | 1 | Required by documentation; Gateway callback discards delivery QoS |
| Gateway forward QoS | 1 | Hardcoded in Gateway sender; Server consumer checks delivery QoS |
| Retain | false on both hops | Gateway sender uses false; Server broker disables retain and consumer checks it; local ingress does not fully enforce it |
| Encoding | UTF-8 JSON, without BOM | Gateway parser does not enforce UTF-8; Server UTF-8 decode does |
| Source payload limit | At most 2048 bytes, including whitespace | Gateway callback and processor check byte length |
| Identity | Registered logical ID bound to topic | Broker credentials/ACL plus Gateway equality/whitelist |
| Authentication | Per-device username/password and exact-topic ACL | Already configured for the two legacy identities |
| Upstream security | Verified TLS, no plaintext fallback | Gateway TLS context and Server broker/client configuration |

The source limit excludes topic/MQTT headers. Clients must budget packet buffers
above the payload limit. Forwarding adds metadata and reserializes JSON, so the
2048-byte **source** limit is not a forwarded-object size limit.

The baseline local development broker is generated loopback-only, authenticated,
with no local TLS and `persistence false`. The DATN profile selects host port
8884; the standalone mock profile selects 8883. These are configuration facts,
not proof that a physical Node can reach a listener. No listener, credentials,
or runtime configuration is changed by this milestone.

QoS 0 publications are not upgraded by a QoS 1 subscription. The current
Gateway can receive QoS 0 and publish the result upstream at QoS 1. MQTT 3.1.1
live delivery can also clear the retain flag, so inspecting that flag alone
does not prohibit retained source publications. Input-QoS admission and a local
broker retain prohibition remain implementation/deployment gaps.

## 3. Exact source and forwarded envelopes

A source payload MUST contain exactly these fields:

| Field | Type and requirement |
| --- | --- |
| `device_id` | String matching `^node_[0-9]{2}$` and explicitly registered |
| `message_id` | Hyphenated RFC 4122 UUIDv4 string |
| `timestamp` | Valid extended UTC date/time with uppercase T/Z and seconds |
| `measurements` | Nonempty flat object of permitted finite numeric fields |

No top-level `profile`, `schema_version`, `firmware`, `gateway_id`, or
`processed_at` is allowed in a source message. No duplicate object members,
unknown fields, strings, booleans, nulls, arrays, or nested objects are allowed
within measurements. Zero is a valid measurement where its bounds permit it;
it MUST NOT stand in for missing data.

The [Core fixture](fixtures/mixed-node01-core.json) is the canonical complete
initial physical-Node example. All fixture timestamps are fixed January 2026
documentation values. Do not publish them into the active Gateway.

Gateway constructs the forwarded payload by preserving the four source fields
and adding exactly:

| Added field | Requirement |
| --- | --- |
| `gateway_id` | Configured string; currently `gw_01`. Preserve acceptance of any string; do not invent a new regex |
| `processed_at` | Gateway acceptance time, `YYYY-MM-DDTHH:MM:SS.sssZ`, exactly three fraction digits |

The [forwarded Core fixture](fixtures/forwarded-node01-core.json) is an exact
six-field flat object. It is not a nested envelope and not the mock receiver's
console wrapper. Forwarding MUST NOT rename measurements, convert units,
replace the Node timestamp, change UUID spelling, or regenerate `processed_at`
on retry. JSON whitespace/order can change during initial serialization;
the committed forwarding bytes remain unchanged on outbox retries.

## 4. Device identity and permissions

| Device | Baseline profile | Target profile |
| --- | --- | --- |
| `node_01` | BME280 three-field subset | `esp32_c3_combined`: all 30 registered fields |
| `node_02` | ENS160 three-field subset | `ens160_legacy`: same three fields, unchanged |

The physical ESP32-C3 initially owns `node_01`. Stop using the mock publisher
under that identity during a later deliberate hardware handoff. A mock and real
board must not silently contribute indistinguishable data to the same identity.

- MQTT username MUST equal logical `device_id`.
- Source topic ownership MUST be granted by broker ACL; the payload is not
  authentication. Subscribers cannot recover a publisher's username from a
  normal MQTT 3.1.1 message.
- MQTT client ID MUST be unique among simultaneous clients. A stable value
  such as `c3-node_01-a1b2c3` is recommended; it is distinct from the username
  and is not an authentication token.
- Record logical ID ↔ hardware/MAC mapping privately. Do not put credentials
  or a hardware inventory in fixtures.
- Additional Nodes require credentials/ACL, a Gateway registration, and a
  matching Server device-profile registration. Do not accept every `node_NN`
  automatically. New hardware may reuse a profile, but never change field types.
- Logical IDs must be unique across Gateways because the Server deduplication
  key does not include `gateway_id`.

No credentials are created or authentication redesigned in 04.1.

## 5. One registry, two transmission profiles

**Core Telemetry** is the recommended initial publisher payload: 11 fields
covering BME280 (3), AHT2x (2), ENS160 (3), and downstream INA219 rail (3).
If some sensors are unavailable, publish any nonempty valid subset of those
Core fields. A full Core packet is an example, not a requirement that every
sensor always be available.

**Core + Extended Diagnostics** uses the same envelope and registry and may
include 19 additional fields. Its physical values may also be partial. The
backend accepts the complete registered field set for `node_01` regardless of
which transmission profile firmware chooses; profile selection is not sent on
the wire and does not change authentication or numeric typing.

Environmental temperature/humidity/pressure and INA219 physical values MUST
be written as Influx floats. Gas values and status/age diagnostics MUST be
written as Influx integers. JSON `integer` means **integer-valued number**:
`2` and `2.0` both validate. Producers SHOULD serialize integer fields with
integer tokens; strings and booleans never qualify. Types depend only on
measurement names.

<!-- measurement-table:start -->
| Field | Category | Sensor | JSON / Influx | Unit | Range |
| --- | --- | --- | --- | --- | --- |
| `temperature_c` | core | bme280 | number / float | degC | [-40, 85] |
| `humidity_pct` | core | bme280 | number / float | %RH | [0, 100] |
| `pressure_hpa` | core | bme280 | number / float | hPa | [300, 1100] |
| `aht2x_temperature_c` | core | aht2x | number / float | degC | [-40, 85] |
| `aht2x_humidity_pct` | core | aht2x | number / float | %RH | [0, 100] |
| `aqi` | core | ens160 | integer / integer | index | [1, 5] |
| `tvoc_ppb` | core | ens160 | integer / integer | ppb | [0, 65000] |
| `eco2_ppm` | core | ens160 | integer / integer | ppm | [400, 65000] |
| `ina219_load_voltage_v` | core | ina219 | number / float | V | [0, 16) |
| `ina219_current_ma` | core | ina219 | number / float | mA | (-400, 400) |
| `ina219_power_mw` | core | ina219 | number / float | mW | (-6400, 6400) |
| `bme280_temperature_calibrated_c` | extended | bme280 | number / float | degC | [-60, 105] |
| `bme280_temperature_offset_c` | extended | bme280 | number / float | degC | [-20, 20] |
| `aht2x_temperature_calibrated_c` | extended | aht2x | number / float | degC | [-60, 105] |
| `aht2x_temperature_offset_c` | extended | aht2x | number / float | degC | [-20, 20] |
| `ina219_supply_voltage_v` | extended | ina219 | number / float | V | (-0.04, 16.04) |
| `ina219_shunt_voltage_mv` | extended | ina219 | number / float | mV | (-40, 40) |
| `bme280_present` | extended | bme280 | integer / integer | 1 | [0, 1]; enum 0, 1 |
| `bme280_available` | extended | bme280 | integer / integer | 1 | [0, 1]; enum 0, 1 |
| `aht2x_present` | extended | aht2x | integer / integer | 1 | [0, 1]; enum 0, 1 |
| `aht2x_available` | extended | aht2x | integer / integer | 1 | [0, 1]; enum 0, 1 |
| `ens160_present` | extended | ens160 | integer / integer | 1 | [0, 1]; enum 0, 1 |
| `ens160_available` | extended | ens160 | integer / integer | 1 | [0, 1]; enum 0, 1 |
| `ina219_present` | extended | ina219 | integer / integer | 1 | [0, 1]; enum 0, 1 |
| `ina219_available` | extended | ina219 | integer / integer | 1 | [0, 1]; enum 0, 1 |
| `ina219_out_of_range` | extended | ina219 | integer / integer | 1 | [0, 1]; enum 0, 1 |
| `ens160_status` | extended | ens160 | integer / integer | code | [0, 255]; enum 0, 1, 2, 3, 255 |
| `ens160_compensation_source_code` | extended | ens160 | integer / integer | code | [0, 2]; enum 0, 1, 2 |
| `environment_sample_age_ms` | extended | sampling | integer / integer | ms | [0, 6000] |
| `power_sample_age_ms` | extended | sampling | integer / integer | ms | [0, 2000] |
<!-- measurement-table:end -->

All endpoints in the registry are finite. Brackets denote inclusive bounds;
parentheses denote exclusive bounds. Sparse enumerations additionally restrict
`ens160_status` to `0,1,2,3,255` and compensation source to `0,1,2`.

Legacy meanings remain unchanged: `temperature_c` is raw **BME280**, not an
AHT2x fallback or adjusted temperature. `humidity_pct` and `pressure_hpa` are
BME280 values. AHT2x has its own fields. ENS160 `eco2_ppm` is equivalent CO2.

### Newly fixed engineering policy

The following are new target decisions, not claims about baseline enforcement:

- Default INA219 profile assumes a **0.1 ohm shunt**, 16 V bus range and ±40 mV
  shunt range. Load voltage is `[0,16) V`; signed current `(-400,400) mA`;
  signed power `(-6400,6400) mW`; supply voltage `(-0.04,16.04) V`;
  shunt voltage `(-40,40) mV`. They are conservative contract bounds around the
  current firmware's calculations. A different shunt/range needs profile review,
  not silent acceptance of larger values.
- INA219 measures the **downstream peripheral supply rail**, not total
  ESP32-C3 board consumption. `power_mW = load_V × current_mA`; current and
  power can be negative. No peak current or accumulated energy is implied.
- Offsets are limited to `[-20,20] degC`; calibrated temperatures to
  `[-60,105] degC`. Current defaults are -2 and -4 degC, but calibration on the
  actual board remains necessary. Producers derive adjusted values from the
  same raw sample and offset; receivers do not require exact floating-point
  equality or require optional raw/adjusted/offset fields to appear together.
- Maximum age at snapshot construction is **6000 ms environmental** and
  **2000 ms power**, inclusive. These are initial sampling-policy budgets,
  not the Gateway's separate 120-second ingress freshness allowance.

## 6. Validity, missing data, and diagnostics-only packets

Node producers MUST:

1. Omit physical values after initialization failure, failed/invalid sampling,
   nonfinite calculation, or contract-range violation.
2. Omit values beyond their snapshot age budget. Compute ages with wrap-safe
   monotonic arithmetic; do not interpret a zero/uninitialized sample timestamp
   as a fresh sample.
3. Never fill missing values with zero/null, clamp readings, reuse old physical
   values with a fresh timestamp, or switch sensor provenance.
4. Require `bmeOK/ahtOK` for those physical values. Require `ensOK`, status 0
   and valid AQI for gas data. Require INA219 `available` and no range error
   for power values.
5. Apply each registry range independently before serialization. For example,
   firmware accepts BME280 pressure below 1200 hPa but MQTT still stops at
   **1100 hPa inclusive**. Omit an excessive pressure value and count the omission
   locally; other valid fields can remain. Do not invent a counter field.
6. Suppress all publishing before valid UTC synchronization. Sensor acquisition,
   display, HTTP, Wi-Fi recovery and OTA must continue independently.
7. Keep each emitted measurements object nonempty. Skip an empty Core packet.

Extended presence/availability/range flags use integer 0/1. Availability reflects
the driver result at the latest completed acquisition; it does not certify that
every possible field passed the narrower MQTT bounds. Presence means an address
ACK, not a correct sensor type or valid conversion.

When diagnostic fields are present, receivers MUST reject these contradictions:

- `<sensor>_present=0` with `<sensor>_available=1` or physical values from that sensor.
- `<sensor>_available=0` with physical values from that sensor.
- Nonzero/unread `ens160_status` with `ens160_available=1` or any ENS160 gas value.
- `ina219_out_of_range=1` with `ina219_available=1` or any INA219 physical value.

Omitted flags are unknown and MUST NOT invalidate legacy physical-only packets.
Adjusted temperatures and supply/shunt voltages count as physical values.
Offsets, ages, status codes and compensation selection do not.

A diagnostics-only packet is valid **only** for a profile allowing Extended
fields, with at least one freshly observed registry field marked
`diagnostics_only_anchor=true`: presence, availability, ENS160 status, or INA219
range status. Offsets/ages/compensation alone are insufficient. The normal
envelope, UTC synchronization, size, type, range, identity and freshness rules
still apply. The [diagnostics-only fixture](fixtures/diagnostics-only-node01.json)
shows a failure snapshot without fabricated physical values.

`ens160_status=255` explicitly means no successful status read, and suppresses
gas values. Compensation codes are 0 none, 1 raw AHT2x, 2 raw BME280. Code 0
means no new compensation this cycle, not that previously written hardware
compensation was cleared.

`environment_sample_age_ms` uses the latest completed environmental batch
timestamp, even for a failed batch; it is not a per-sensor conversion timestamp.
`power_sample_age_ms` uses a successful power timestamp and is omitted after a
failed power acquisition. Diagnostic status itself must be freshly observed;
the publisher may need status-observation bookkeeping that firmware lacks today.
Backend type/range checks cannot prove an acquisition actually occurred.

| Wire group | Existing Node symbols used by a future publisher |
| --- | --- |
| BME280 | `Sensors::Reading.temperature/humidity/pressure`; `temperatureCal`; `bmePresent/bmeOK` |
| AHT2x | `ahtTemperature/ahtHumidity/ahtTemperatureCal`; `ahtPresent/ahtOK` |
| ENS160 | `aqi/tvoc/eco2/ensStatus/ensCompensationSource`; `ensPresent/ensOK` |
| INA219 | `PowerMonitor::Reading.loadVoltageV/supplyVoltageV/shuntVoltageMv/currentMa/powerMw`; `present/available/outOfRange` |
| Age/offset | Both `updatedAt` values and snapshot monotonic time; `Sensors::BME280_TEMP_OFFSET/AHT2X_TEMP_OFFSET` |

## 7. Time, identity, replay, and delivery

New Node publishers MUST emit `YYYY-MM-DDTHH:MM:SS.sssZ`. Source readers MUST
also preserve baseline acceptance of whole-second timestamps and other decimal
fraction lengths. This is an intentional compatibility exception, not permission
for new firmware to choose arbitrary precision. Numeric offsets, lowercase T/Z,
invalid calendar dates and leap seconds are rejected. `processed_at` always
requires exactly three fraction digits.

`timestamp` is the UTC time when a new immutable snapshot is constructed from
fresh acquisition/status data. Capture it once. Extended ages describe the
acquisition-to-snapshot lag; both sensors may have different completion times.
A retry retains the original bytes, timestamp and message ID. Creating a new
snapshot does not permit including measurements beyond their age budget.

At first Gateway acceptance:

```text
Gateway now - 120 seconds <= source timestamp <= Gateway now + 30 seconds
```

Both endpoints are inclusive. Unsynchronized Nodes publish nothing. Old queued
Node messages do not get their time changed; they may expire before acceptance.
After durable acceptance, Gateway retries and Server reception MUST NOT reapply
this arrival-time window. Delayed data retains its source event time. Influx
currently truncates fractions beyond nine digits; new millisecond emissions
avoid additional source precision ambiguity.

One new snapshot MUST receive one random RFC 4122 UUIDv4. Producers SHOULD emit
lowercase; readers retain uppercase compatibility. MQTT packet IDs, a rebooted
counter, and a new UUID per retry are not substitutes. Gateway forwards the
original UUID spelling, but replay identity is `(device_id, lowercase UUID)`.
Replay claims persist in SQLite for at least 600 seconds; pending outbox rows
protect their IDs beyond TTL. After claim expiry the separate timestamp test
still applies. Never change a timestamp/value while reusing a logical UUID.

The Server persists the same case-normalized key in its inbox. First accepted
payload wins, including a duplicate with different values or Gateway identity.
Transport duplicates may occur; the Server must handle them idempotently.

| Boundary | What is established; what remains unconfirmed |
| --- | --- |
| Node receives local broker PUBACK | Broker received publication; Gateway may not have received/accepted it |
| Gateway callback receives message | RAM admission only; not a SQLite commit |
| Gateway `ACCEPTED` | Replay claim and forwarding payload committed atomically to SQLite |
| Gateway receives remote broker PUBACK | Upstream broker receipt; outbox may be removed; not consumer/Influx commit |
| Server consumer sends PUBACK | Valid packet durably entered inbox, or an existing duplicate was recognized; not Influx commit |
| Server `STORED` / database query | Influx write succeeded and local delivered state was recorded |

There is no end-to-end exactly-once guarantee or Node-visible application
acceptance receipt. The local Gateway subscription currently has a clean
session, automatic ACK and a bounded RAM queue. Messages while unsubscribed,
before durable insertion, or refused for capacity can be lost after a Node
PUBACK. Outbox/inbox capacity, persistent broker state and storage hardware
also limit recovery guarantees. No new ACK protocol is introduced in 04.1.

Rate limits remain 5 messages/second/device with burst 10; malformed packets on
an identified topic consume quota. Begin with a five-second snapshot cadence.
An optional one-second power-only cadence is a publisher choice, not a schema
change. Forwarding remains paced and retryable; configuration budgets and SQL
transactions must remain unchanged during the field extension.

## 8. Storage and Grafana mapping

Preserve bucket and measurement `telemetry`. Preserve tags `device_id`,
`gateway_id` (current reversible `b64:` encoding), and lowercase `message_id`.
Preserve string fields `source_message_id`, `source_timestamp` and
`processed_at`. Write the original source event time at nanosecond precision;
do not replace it with Gateway or Server receipt time.

The baseline writer chooses integer for every `node_02` field and float for
every other device. Target writers MUST instead look up each measurement's
`influx_type`. Thus `aqi=2` on either registered Node becomes `aqi=2i`, while
`ina219_current_ma=25` becomes `ina219_current_ma=25.0`. Merely extending
whitelists would otherwise conflict with existing gas integer fields, or
truncate newly allowed physical values on an integer-selected device.

Keep current message-ID tag identity: it distinguishes different messages with
identical event times and makes repeated writes deterministic. Its increasing
cardinality, infinite default bucket retention and unexpired delivered-inbox
records need later capacity review. Do not remove tags or rewrite old points
as part of this additive contract.

| Grafana group | Registry fields / required treatment |
| --- | --- |
| BME280 | `temperature_c/humidity_pct/pressure_hpa`; label raw temperature explicitly |
| AHT2x | Separate `aht2x_temperature_c/aht2x_humidity_pct`; compare without relabeling BME280 |
| ENS160 | `aqi/tvoc_ppb/eco2_ppm`; allow selection of mixed `node_01` as well as legacy `node_02` |
| INA219 | `ina219_load_voltage_v/ina219_current_ma/ina219_power_mw`; label downstream peripheral rail, permit signed values |
| Calibration | Distinct adjusted-temperature/offset panels with raw/adjusted labels |
| Health and freshness | Availability/presence/range/status and age fields; no zero-fill for missing physical data |

The current 17 panels hardcode the two device/sensor assignments and have no
device selector. Later dashboards should select device (and Gateway where
needed), group away per-message tags before aggregation, use last for
categorical/status fields and suitable numeric aggregation for physical values.
Overall source age is not proof of connectivity or freshness of every sensor.
No dashboard JSON is changed in this milestone.

## 9. Fixtures and offline verification

[Fixture catalog](fixtures/index.json) records every case's topic, envelope,
transmission profile, current/target expectation, controlled clock, purpose and
intended component tests. Metadata is separate from the exact wire payloads.
Gateway reason codes in the catalog follow source validation order. Server
`REJECTED` denotes its `InvalidMessage` exception, not a newly invented wire ACK.

- Legacy: [node_01](fixtures/legacy-node01.json) and [node_02](fixtures/legacy-node02.json).
- Proposed: [Core](fixtures/mixed-node01-core.json), [Extended](fixtures/mixed-node01-extended.json), [forwarded Core](fixtures/forwarded-node01-core.json), and [diagnostics only](fixtures/diagnostics-only-node01.json).
- Negative: [invalid fixture directory](fixtures/invalid/); includes metadata,
  mismatch, numeric types, booleans, nulls, unknown fields, bounds, UUID/time,
  emptiness, nesting, device permissions, diagnostic contradictions and stale/future time.
- [Duplicate keys](fixtures/invalid/duplicate-keys.raw.json) is syntactically valid
  JSON text with deliberately non-unique members. Feed its raw bytes to parsers;
  normal parse/reserialize would erase the test.

Clock is fixed at `2026-01-01T00:00:01.000Z`. Server checks wrap source fixtures
with fixed Gateway metadata; the Server does not see the Node's original topic.
Consequently a topic mismatch can be valid as a forwarded payload, and a
source-supplied Gateway key can disappear into a valid hypothetical six-field
projection. This does not imply Gateway would forward either invalid source.

Run from the repository root:

```sh
python3 -B tools/check_m04_contract.py
python3 -B -m unittest discover -s tools -p 'test_*.py'
Gateway/.venv/bin/python -B tools/check_m04_contract.py --current
Gateway/.venv/bin/python -B tools/check_m04_contract.py --target
python3 -B tools/generate_m04_runtime.py --check
python3 -B tools/check_links.py
git diff --check
```

The first command requires only Python 3.11+ stdlib and is exercised by
Repository Security CI through the new scoped unit tests. The optional
`--current` command uses the existing Gateway environment's jsonschema package.
It validates the manifest JSON Schema and calls actual `Processor.process` with
memory-only acceptance/log adapters and an injected clock, plus pure Server
validation/line serialization. It never constructs a Processor, MQTT client,
TLS connection, inbox or outbox. Its `ACCEPTED` result proves reaching an
acceptance stub, not durability or live delivery.

`--target` checks all catalog cases through the implemented Gateway and Server
validators in memory. `--current` is a **baseline** comparison for the pinned
pre-04.2 checkout: mixed packets are expected to fail
today's implementation. Once 04.2 changes those validators, replace that
baseline comparison with target backend tests; do not change historical catalog
expectations or use baseline failures to weaken the implementation. The default
offline checks continue to permit additive runtime field/profile extensions
while checking preservation of the six legacy definitions.

Actual initial results: 30 fields; 28 catalog cases; compact source Core
**363 bytes**, Extended **865 bytes**; forwarded Core **426 bytes**. Legacy
inputs pass current validators; proposed mixed inputs fail them as expected.
Boundary, encoding, integer-valued, contradictory-state and payload-size
regressions are automated. These checks are contract evidence, not physical
hardware, broker, InfluxDB or Grafana runtime verification.
