# Current processing implementation

Milestone 03 supersedes the original forwarding/outage description below. The
current single owner commits replay and an exact serialized forwarding payload in
the same SQLite transaction, then runs paced FIFO delivery independently of new
Node traffic. Rows remain pending through failures and uncertainty until Server
PUBACK and cleanup commit. See [outbox architecture and executed evidence](DURABLE_OUTBOX_REPORT.md)
and [configuration and counters](OUTBOX_CONFIGURATION.md). The historical MVP
account below explains the pre-outbox baseline; its no-outbox statements and
accepted=confirmed+failed equation no longer describe current behavior.

# Historical MVP implementation

## Modules and flow

src/gateway/config.py merges common TOML with environment overrides. Secrets come
only from named environment variables; the shell runner loads a protected file.
Server TLS is mandatory and replay retention shorter than 600 seconds is rejected.

src/gateway/mqtt.py uses Paho callback API VERSION2 and MQTT 3.1.1 with unique
UUID client IDs, QoS 1, no retain. SSLContext uses the configured CA and keeps
certificate and hostname verification enabled. Network loops reconnect with
1–16 second exponential backoff. Connection state is distinct from subscription
readiness (SUBACK) and publish confirmation. Logging includes connection events
without credentials. An offline server does not prevent processing local input.

src/gateway/__main__.py receives local messages into a bounded 1000-item queue.
A single worker serializes processing, SQLite access and counters; slow forwarding
does not block Paho's network loop. At queue saturation it emits INGRESS_QUEUE_FULL
and drops the input; this overload event is outside processed-message counters.
There is no durable ingress/outbox. Publish failures are not classified as hostile
data. Atomic summary replacement provides machine-readable process-lifetime counters.

src/gateway/processing.py implements:
1. Exact node/<device>/data topic, configured whitelist.
2. Independent monotonic token bucket, including malformed traffic in quota.
3. 2048-byte limit, UTF-8 JSON, nonfinite and duplicate-key rejection.
4. Draft 2020-12 schema + FormatChecker, UUIDv4/UTC Z checks, identity binding,
   per-device sensor fields; booleans cannot stand in for numbers.
5. UTC freshness check with past=120 seconds, future=30 seconds.
6. Atomic SQLite replay claim (WAL and a composite primary key), expiry cleanup.
7. Source-preserving forward metadata and QoS 1 acknowledgement timeout.

Schema errors precede identity errors; identity errors precede sensor mapping errors.
Unknown measurement fields are SCHEMA_INVALID; valid global fields assigned to the
other device are SENSOR_FIELDS_NOT_ALLOWED. Strictly invalid nonfinite JSON is
INVALID_JSON. UUID cache keys normalize case without altering forwarded source data.

## Replay and outages

IDs are durably claimed when accepted, **before** attempting forwarding. This
prevents concurrent/restart duplicate acceptance and preserves the accepted-ID
contract even when forwarding fails. A retry of an accepted but failed message is
REPLAY_DETECTED for 600 seconds. This intentionally favors anti-replay over delivery
retries. Accepted=confirmed+failed after each completed processing operation.
received=accepted+sum(rejected_by_reason). ACCEPTED and terminal result are separate
JSONL events; count terminal events when reconciling messages.
Counters reset on process restart; replay state survives. Cache cleanup uses UTC
wall time; deploy with a synchronized clock. Malicious clock rollback is outside MVP.

Confirmed means Paho observed PUBACK from the server broker. It does not prove the
receiver/backend stored anything. A timeout is delivery-ambiguous: Paho may later
retransmit QoS 1 data while that message remains queued. A later PUBACK does not
retroactively increment confirmed counters. Receiver deduplicates/labels by
(device_id,message_id); exactly-once is not claimed. There is no durable outbox.
A sudden shutdown can lose input; outage/recovery behavior is tested explicitly.

## Mocks, tests and reports

scripts/node.py supports count, rate, deterministic seed, device, intentional malformed,
range, stale/future, wrong sensor/identity, oversize, replay and unauthorized-topic
scenarios. Seed fixes UUIDs/measurements; current UTC remains dynamic for freshness.
A replay as the first scenario generates one valid message. Mixed mode is repeatable
in scenario selection. scripts/receiver.py prints source data and duplicate status.

tests/unit validates boundaries with a fake monotonic clock, strict schema errors,
independent quotas, replay persistence/expiry and failure accounting.
tests/integration runs real brokers and real gateway subprocesses on isolated state
paths. Broker denials are checked by absence of delivery and broker logs, rather
than assuming a successful publisher PUBACK grants authorization. tests/stress
samples gateway process CPU and RSS and produces raw numeric summaries.

scripts/report.py derives acceptance results from executed JUnit test cases.
No results are hardcoded as PASS. scripts/test.sh runs the whole suite sequentially.
Generated VM user units in .local/systemd/ run unprivileged as the current user. No root or host networking
configuration was changed. The bootstrap was exercised in this VM; ARM deployment
instructions have not been exercised on a physical Pi.

## Contract/config changes

The schema and SRS requirements are unchanged; specification paths were relocated.
common.toml is the canonical reference (the redundant original differed only in its CA path),
with the test CA path moved from certs/mock_ca.crt to .local/runtime/mock-ca.crt to colocate
generated test assets in an ignored, protected directory. vm.toml inherits defaults;
pi.toml changes server endpoint and installed state/log/CA paths. The example Pi
server name intentionally fails until replaced with the real server.

## Technical references consulted

- [Mosquitto broker configuration](https://mosquitto.org/man/mosquitto-conf-5.html):
  ACL username/topic rules, password files, listener and TLS configuration. Installed
  Mosquitto 2.0.22's own help and packaged files were inspected; real tests validate syntax.
- [Paho Python client](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html):
  callback API VERSION2, wait_for_publish and is_published behavior, reconnection.
- [Python 3.13 venv](https://docs.python.org/3.13/library/venv.html): isolated environments.
- [uv managed Python](https://docs.astral.sh/uv/guides/install-python/):
  parallel standalone CPython installation without replacing system Python.


Generated data is confined to .local/: runtime/ for credentials and TLS, state/
for replay SQLite, logs/ for processing output, reports/ for current evidence,
history/pre-refactor/ for historical evidence, downloads/ for distro archives,
cache/ for Python/pytest/uv caches and test-runs/ for isolated test state.
The .venv/ and .tools/ trees retain their existing paths and contents.
