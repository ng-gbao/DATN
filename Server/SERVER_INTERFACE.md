# Gateway-to-Server MQTT interface

This document records the legacy baseline. The approved
[Milestone 04.1 target contract](../docs/contracts/m04/README.md) defines
additive Core/Extended fields supported by the Milestone 04.2 backend source.
See the [implementation report](../docs/contracts/m04/implementation-report.md)
for verification, transport limitations and Server-first rollout requirements.

The baseline below describes the original SimuGW interface, using source code,
schema and checked-in configuration. All identifiers below are mock/configuration
examples. No live credentials or device identifiers are included.

## MQTT transport

| Item | Implemented contract |
| --- | --- |
| Publish topic | `gateway/forward` (`server_mqtt.topic`); one shared topic for all devices. No per-device Server topics. |
| Protocol | MQTT 3.1.1 over TCP/TLS, Paho MQTT 2.x |
| Publication | QoS **1**, `retain=false`, enforced by `Connection.publish()` |
| VM endpoints | Standalone mock TLS: `127.0.0.1:8883`; co-hosted DATN profile: `127.0.0.1:8884`; Local Node ingress: 1883 |
| Pi endpoint | `mqtt.example.invalid:8883` is an unusable placeholder to replace for deployment |
| TLS | Mandatory; certificate chain and hostname/IP verification enabled. Default trust is the configured CA file; explicit `tls_trust="system"` uses system trust. No plaintext fallback. Generated mock broker configuration sets minimum TLS 1.2. |
| Authentication/ACL | Anonymous access disabled; separate authenticated Gateway publish-only and receiver read-only roles for `gateway/forward`. Mock setup uses passwords, not client certificates. Obtain secrets separately. |
| Confirmation | Default publish acknowledgement timeout: 10 seconds. `FORWARDED_CONFIRMED` means Paho observed the broker PUBACK, not that a consumer or database stored the message. |

The topic and endpoint are configurable. `config/vm.toml` inherits common defaults;
`config/pi.toml` changes the Server host and CA path. Gateway authentication is read
from the environment variables named by `server_mqtt.username_env` and
`server_mqtt.password_env`. Consumers need their own read-authorized account.
Client IDs must be unique; the provided connection helper generates UUID-based IDs.

Sources: [MQTT implementation](../Gateway/src/gateway/mqtt.py),
[TLS/config loader](../Gateway/src/gateway/config.py),
[defaults](../Gateway/config/common.toml), [VM overrides](../Gateway/config/vm.toml),
[Pi overrides](../Gateway/config/pi.toml), [Server ACL](../Gateway/config/server.acl),
[broker provisioning](../Gateway/scripts/provision.py).

## Forwarded JSON

The MQTT payload is a JSON object serialized by `json.dumps(..., allow_nan=False)`
and sent as UTF-8. It contains exactly these six required fields; there are no
optional top-level fields or envelope. JSON member order is immaterial.

| Field | JSON type | Meaning and constraints |
| --- | --- | --- |
| `gateway_id` | string | Added from `gateway.id`; default mock value `gw_01`. No format regex or whitelist for this value is enforced by the processor. |
| `device_id` | string | Source ID matching `^node_[0-9]{2}$`, also required to be in the configured device whitelist and match the Node ingress topic. |
| `message_id` | string | Source UUIDv4 with RFC 4122 variant, in hyphenated UUID format. Original case is preserved in the forwarded payload. |
| `timestamp` | string | Original device measurement time in UTC; preserved unchanged. |
| `processed_at` | string | Gateway processing time in UTC, generated at durable acceptance and preserved on retries; always includes three fractional second digits. Not Server receipt or database commit time. |
| `measurements` | object | Original nonempty set of permitted numeric measurements; no renaming, unit conversion or aggregation. |

Source `timestamp` must be a valid calendar datetime in the form
`YYYY-MM-DDTHH:MM:SS[.fraction]Z`: uppercase `T` and `Z`, seconds required,
optional fractional seconds. Numeric UTC offsets, lowercase `z`, basic dates and
week dates are rejected. `processed_at` uses `YYYY-MM-DDTHH:MM:SS.sssZ`.

Individual measurement fields are optional, but at least one field from the
device's assigned set is required. Bounds are inclusive.

| Configured mock device | Field | JSON type | Allowed range / unit |
| --- | --- | --- | --- |
| `node_01` | `temperature_c` | number | −40 to 85 °C |
| `node_01` | `humidity_pct` | number | 0 to 100 % |
| `node_01` | `pressure_hpa` | number | 300 to 1100 hPa |
| `node_02` | `aqi` | integer | 1 to 5, AQI index |
| `node_02` | `tvoc_ppb` | integer | 0 to 65000 ppb |
| `node_02` | `eco2_ppm` | integer | 400 to 65000 ppm |

`number` permits integer or fractional numeric values. JSON Schema `integer`
means an integer-valued number (for example, `2.0` can validate); consumers must
not assume Python `json.loads()` always returns `int` for these fields. Strings,
booleans and `null` are not measurements. Unknown fields are rejected.

The checked-in [Node schema](../Gateway/config/node_data.schema.json) describes only the
four source fields and disallows additional properties. It cannot be applied
unchanged to the forwarded object, which adds two metadata fields. There is no
separate checked-in forwarded-message schema. A consumer can check the six-field
envelope and validate its four-field source projection against the Node schema,
with the processor's supplemental rules.

Sources: [processor, including timestamp checker and forward construction](../Gateway/src/gateway/processing.py),
[Node schema](../Gateway/config/node_data.schema.json),
[device field assignments](../Gateway/config/common.toml).

## Validation and anti-replay

Only accepted data is forwarded. The implemented worker checks, in order:

1. Exact ingress topic `node/<device_id>/data`, configured whitelist, then a
   per-device token bucket (default 5 messages/second, burst 10). Malformed traffic
   consumes quota too.
2. Source payload size at most 2048 bytes; JSON parsing rejects duplicate object
   keys, malformed input and nonfinite constants such as `NaN` and `Infinity`.
3. Draft 2020-12 schema/type/range validation, supplemental UUIDv4/variant and
   strict UTC timestamp checks, topic/payload device equality, then assigned
   measurement fields.
4. Source timestamp freshness against Gateway wall time: inclusive interval
   **now − 120 seconds through now + 30 seconds** by default.
5. Atomic SQLite replay claim keyed by `(device_id, lowercase(message_id))`.
   Claims survive process restarts and expire 600 seconds after acceptance by
   default; configuration requires at least 600 seconds. Expiry does not bypass
   the separate freshness check.

The ingress callback also drops oversized payloads and messages exceeding its
bounded queue before the worker runs. The 2048-byte limit applies to Node input,
not to the enlarged forwarded JSON.

Replay claim and the exact forwarded payload commit atomically into the shared
SQLite replay/outbox database **before** forwarding. Accepted rows survive process
restart and retry with bounded pacing/backoff; only confirmed upstream PUBACK
permits removal. Pending IDs remain replay-protected even beyond their normal
TTL. A timeout is ambiguous and retries may duplicate delivery. Consumer
processing must be idempotent on
`(device_id, message_id)`; lowercase UUIDs when constructing that key to match
Gateway replay semantics. Neither QoS 1 nor the Gateway promises exactly-once
delivery.

Reason codes, counters, connection health and latency are logs/summary data;
they are **not fields or separate publications** on this interface. Rejected data
is not sent to the Server topic. Broker authentication and ACL establish the
publisher's permissions; MQTT 3.1.1 messages do not expose the original publisher
username to the consumer.

Sources: [processor/replay cache](../Gateway/src/gateway/processing.py),
[ingress limits](../Gateway/src/gateway/ingress.py),
[MQTT delivery](../Gateway/src/gateway/mqtt.py), [defaults](../Gateway/config/common.toml),
[SRS §§4–6](../Gateway/docs/SRS.md).

## Valid example

Topic: `gateway/forward`; QoS: `1`; retain: `false`.
All values are dummy data. This illustrates a forward accepted near the displayed
time; replaying it through Gateway ingress later requires a fresh timestamp and
new UUIDv4.

```json
{
  "gateway_id": "gw_01",
  "device_id": "node_01",
  "message_id": "12345678-1234-4234-9234-123456789abc",
  "timestamp": "2026-11-14T10:00:00Z",
  "processed_at": "2026-11-14T10:00:00.150Z",
  "measurements": {
    "temperature_c": 26.4,
    "humidity_pct": 61.5,
    "pressure_hpa": 1008.2
  }
}
```

## Python consumer and InfluxDB considerations

A compatible Python consumer should use MQTT 3.1.1, verified TLS, its own
read-authorized credentials and a unique client ID; subscribe to `gateway/forward`
at QoS 1. With Paho 2.x, the project's helper uses callback API `VERSION2` and
resubscribes in `on_connect`, waiting for SUBACK before marking itself ready.
Decode/validate JSON, handle malformed messages without terminating the receive
loop, and make database writes idempotent across reconnects and consumer restarts.
Arrival time can be later than the Gateway freshness window; that window was
checked at acceptance, not at consumer receipt.

[The mock receiver](../Gateway/scripts/receiver.py) only prints data and labels duplicates
using an in-memory set; it neither persists deduplication nor writes a database.
Its printed `{"duplicate": ..., "payload": ...}` wrapper is console output,
**not** the MQTT payload.

The Gateway does not write Influx directly. The Server component implements a
durable consumer, InfluxDB and Grafana; its README documents the telemetry
measurement, event-time precision, field types and retention. The following
explains the transport-to-storage mapping:

| Payload value | Storage consideration |
| --- | --- |
| `timestamp` | Use as the point's event time, parsed as UTC with explicit write precision; do not replace it with `processed_at` or receipt time. |
| `measurements.*` | Map present keys to numeric fields, preserving names, values and units. Missing fields are absent, not zero. Choose consistent database types; normalize integer-valued readings when needed by the chosen write schema. |
| `device_id`, `gateway_id` | Preserve as identity metadata; suitable tag candidates if the chosen schema uses tags for device/gateway selection. |
| `message_id` | Preserve for traceability and durable idempotency. A storage schema must explicitly implement the message key; timestamp alone is not that key. |
| `processed_at` | Preserve as Gateway processing metadata if needed; keep distinct from point event time and Server ingestion time. |

Decide how the database represents distinct messages from the same device with
the same source timestamp; the Gateway imposes no timestamp uniqueness rule.
Do not infer reliable database ingestion from a Gateway PUBACK counter.

Originally extracted by static inspection; maintained for the current Milestone
03 durable outbox contract. Executed verification belongs in the project reports.
