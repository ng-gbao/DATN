# DATN-Server

Gateway → Mosquitto TLS → Python consumer → InfluxDB. The unchanged
[`SERVER_INTERFACE.md`](SERVER_INTERFACE.md) defines the Gateway contract.
Grafana is outside this task.

Requires Docker Engine with Compose v2, OpenSSL and Python 3.13.

```sh
python3.13 scripts/provision.py
docker compose up -d --build --wait
python3.13 -m venv work/venv
work/venv/bin/pip install -r requirements-dev.txt
work/venv/bin/python -m scripts.mock_gateway --count 2 --same-timestamp
docker compose logs consumer
```

Provisioning generates a local CA, a one-year broker certificate with SANs for
`mosquitto`, `localhost`, `127.0.0.1`, random passwords, and an Influx token.
Use `--broker-dns your-host.example` for an additional broker DNS SAN. All secrets
stay in ignored `secrets/`; `.env` is generated from `.env.example`. Provisioning
refuses to overwrite existing secrets. The host directory is mode 0700;
Compose-mounted secret files are readable by service users. The broker copies
its key, password hashes and ACL to a private directory with mode 0600 files.
Clients always verify CA trust and hostname/IP; there is no insecure mode.

Only `127.0.0.1:8883` is published by default. Set `MQTT_BIND_ADDRESS` in `.env`
when remote Gateways need access, and provision the appropriate certificate SAN.
Gateway credentials are username `gateway` and `secrets/gateway_password`;
consumer credentials are separate. No plaintext MQTT listener is configured.
Mosquitto permits only QoS ≤1 and rejects retained publications. Gateways and
the mock publish QoS 1 with `retain=false`; the consumer subscribes at QoS 1.
InfluxDB has no published host port. Versions are pinned: Mosquitto 2.0.22,
Python 3.13.9, Paho 2.1.0 and InfluxDB OSS 2.7.12.

The consumer environment configures broker host/port, CA, client ID, credential
file paths, Influx URL/org/bucket/token file, state and readiness paths (see
`compose.yaml`). Keep its client ID stable across restarts and unique per
consumer installation. Run one consumer per state volume. It uses a persistent
MQTT session, reconnect backoff of 1–16 seconds, and resubscribes on every
connection. `READY` requires a successful QoS 1 SUBACK; the health check also
requires a current processing-loop heartbeat. Database outages are logged and
retried, while the durable inbox continues accepting telemetry.

### Storage and delivery

The Influx bucket defaults to `telemetry` in organization `thesis`, with infinite
retention (`INFLUX_RETENTION=0`). Initialization settings apply only to a new
Influx volume. The local development consumer uses the generated bootstrap
token; replace it with a bucket-write token for a deployed installation.

Measurement `telemetry` uses these columns:

| Kind | Names and meaning |
| --- | --- |
| Tags | `device_id`, lowercase `message_id`, `gateway_id` (`b64:` followed by URL-safe Base64 of the original UTF-8 string) |
| Float fields | `temperature_c` (°C), `humidity_pct` (%), `pressure_hpa` (hPa) |
| Integer fields | `aqi` (index), `tvoc_ppb` (ppb), `eco2_ppm` (ppm); integer-valued JSON numbers normalize to integers |
| String fields | `source_message_id` (original case), `source_timestamp` (original text), `processed_at` (Gateway time) |
| Point time | Original measurement `timestamp`, UTC, explicit nanosecond precision |

Absent readings stay absent. Float readings use Influx's IEEE 754 representation.
Source fractions beyond nine digits truncate to nanoseconds in point time; the
complete original timestamp stays in `source_timestamp`. Influx's native time
range is approximately 1677–2262. Contract-valid points outside that range, or
other permanently rejected writes (HTTP 400/413/422), remain quarantined in
SQLite (`delivered=-1`) and produce an error log; they do not block later points.
Inspect them with SQLite tooling against a backed-up state volume, correct the
storage/configuration issue, and set `delivered=0` to retry. No receipt-time
freshness rule is added: the Gateway already checked freshness.

SQLite WAL with full synchronous commits holds a durable inbox and replay key
`(device_id, lowercase(message_id))`. The first accepted payload wins, including
metadata. MQTT delivery is manually ACKed after that inbox commit. Database
writes are synchronous; only Influx HTTP 204 marks a row delivered. A crash
between the database write and SQLite update replays the same line into the same
Influx point. This makes retries idempotent without a distributed transaction.
Different message IDs at the same device timestamp have separate series and
cannot overwrite each other. Message ID tags increase series cardinality; this
is a deliberate tradeoff for this small thesis pipeline.

Keep the broker, Influx and consumer named volumes, and back them up together.
Delivered replay keys currently have no expiry, matching infinite data retention;
SQLite storage therefore grows with accepted messages. Do not delete state to
restart the stack. `docker compose down` keeps data; `down -v` deletes it.
A Gateway PUBACK means broker acceptance, and a consumer ACK means durable inbox
acceptance; neither proves an Influx write. `STORED` logs indicate HTTP 204.
The upstream Gateway still has the delivery limitations described in its spec.

### Verification

```sh
work/venv/bin/python -m pytest -q
work/venv/bin/ruff check server scripts tests
RUN_INTEGRATION=1 work/venv/bin/python -m pytest -q
docker compose config --quiet
```

Integration tests require a provisioned, healthy local stack. They use fresh
UUIDs, query actual Influx results, and restart the local consumer/broker and
temporarily stop InfluxDB. Without `RUN_INTEGRATION=1`, they explicitly skip.
Tests cover both devices, exact validation, auth/ACL, CA and hostname verification,
plaintext refusal, same-timestamp messages, restart deduplication, reconnect and
durable retries across database outages. Development secrets are never fixtures.

When building behind a trusted TLS-inspecting development proxy, use the optional
BuildKit CA secret (no CA or proxy credentials are baked into the image):

```sh
docker build --secret id=proxy_ca,src=/path/to/trusted-ca-bundle.pem -t datn-server-consumer .
docker compose up -d --no-build --wait
```
