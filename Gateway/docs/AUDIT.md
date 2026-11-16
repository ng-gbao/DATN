# SimuGW Code Review & Security Audit

Audit date: 2026-11-11 WIB / 2026-11-10 UTC. Project: `/home/shazy/DATN_VMware/SimuGW`.
Scope: existing processing testbed and readiness for Raspberry Pi Zero 2W, Debian 13 ARM64, Python 3.13.
Mode: **AUDIT ONLY**. Recommendations below have not been implemented.

## 1. Executive Summary

**Verdict: NOT READY for unattended physical deployment in its current form.**
The functional VM baseline remains valid, but two HIGH findings require correction:
an empty server CA setting silently selects plaintext MQTT despite mandatory TLS,
and the ingress queue bounds message count without bounding payload memory before
the worker's size/rate checks. There is also a confirmed timestamp-contract gap:
the installed schema validator has no active `date-time` format checker.

**10 findings: 0 CRITICAL, 2 HIGH, 4 MEDIUM, 3 LOW, 1 INFO.**
The INFO finding records deliberate delivery tradeoffs, rather than labeling a
documented MVP omission as an implementation failure. No authenticated
cross-device impersonation bypass was identified in the inspected ACL/identity
path. No credential exposure was identified in the application logging reviewed.

Evidence and audit boundaries:

- Read AGENTS.md, README.md, the complete SRS including execution annexes,
  implementation/deployment/refactor/reboot documents, every application module,
  configuration, operational/mock script and test implementation.
- Reviewed the saved regression at
  `.local/reports/reboot-test/20261110T202317.787864Z-regression/`:
  **50 PASS**, no failures/errors/skips, **50.25 seconds**, all 25 acceptance IDs
  PASS, and successful dependency consistency check. This is existing evidence;
  the suite was **not rerun during this audit**.
- Reviewed post-reboot evidence at
  `.local/reports/reboot-test/20261110T201717.250716Z-post/`:
  unattended startup, ordering, TLS 1.3 with verification, 6/6 forwarding,
  authentication/ACL and persisted replay rejection PASS.
- Inspected actual broker configuration, selected service properties, listeners,
  file modes, installed dependency source and existing outage logs. Read-only
  in-memory schema/date parsing checks confirmed F-01. They did not instantiate
  a Processor, open SQLite, connect an MQTT client or publish anything.
- No packages, configurations, services, existing tests or application files
  were changed. SQLite was not opened. No restart, broker probe, stress test,
  exploit or certificate/credential generation was performed. Only this report
  was created. Static consequences are distinguished from observed failures.

Observed VM: Ubuntu 26.04.1, system Python 3.14.4, application Python 3.13.5,
Mosquitto 2.0.22, Paho 2.2.0, jsonschema 4.26.0, systemd 259. All three services
were active/running with NRestarts=0 during inspection. The current brokers bind
only to 127.0.0.1:1883 and 127.0.0.1:8883.

## 2. System Architecture Review

```text
Authenticated node + exact username ACL
  -> local Mosquitto (VM: loopback, plaintext)
  -> Paho receive thread -> 1000-item RAM queue
  -> one processing worker
     topic/whitelist -> device token bucket -> size/JSON/schema
     -> UUID/timestamp parse -> identity/sensor fields -> freshness
     -> SQLite replay claim/commit -> TLS publish/PUBACK wait
     -> JSONL events and atomic summary replacement
  -> mock server broker -> mock receiver
```

The decomposition is suitably small: stdlib, Paho and jsonschema; no unnecessary
service framework or heavyweight storage. The single worker owns SQLite, counters
and token buckets, avoiding shared-state races in normal use. Paho networking
continues on separate threads during a synchronous forwarding wait. Outgoing
Paho queues have a 100-message cap and reconnect backoff is 1–16 seconds.

Trust boundaries are correctly separated: broker credentials establish publisher
identity, ACLs bind that identity to an exact topic, and processing checks the
payload against the topic. A subscriber does not attempt to recover a publisher
username from MQTT message contents. Server PUBACK proves a broker-level exchange,
not receiver processing or backend storage.

Principal limitations are the volatile ingress path, synchronous forwarding,
finite replay history and absence of a durable outbox. Those are important
deployment decisions, but the SRS explicitly permits an MVP without durable
store-and-forward (SRS sections 6.3 and 12).

## 3. Processing Logic Findings

### F-01 — MEDIUM: RFC3339 format validation is inactive

- **Classification / location:** Confirmed contract defect.
  `src/gateway/processing.py:53`, `:106–115`;
  `config/node_data.schema.json:17–20`; `requirements.lock:1–11`.
- **Explanation:** Creating `FormatChecker()` does not ensure every format is
  supported. Installed jsonschema registers `date-time` only if its optional
  validator is importable. That checker is absent here. The schema therefore
  checks only that the timestamp is a string ending in `Z`; Python's
  `datetime.fromisoformat()` accepts a broader language than RFC3339.
- **Trigger / likelihood:** An authorized node supplies a fresh timestamp in
  basic ISO or ISO week-date form. This is easy to trigger and does not require
  another device's credentials.
- **Impact:** Noncontract timestamps can be forwarded to a stricter consumer.
  This is not a demonstrated bypass of the numerical freshness window or ACL.
- **Evidence:** Read-only inspection returned
  `'date-time' in FormatChecker().checkers == False`. Against the actual schema,
  `20261110T202338Z` and `2026-W46-2T20:23:38Z` both returned `schema_valid: true`
  and parsed to `2026-11-10T20:23:38+00:00`. They were not submitted to the running
  gateway; substituting a current equivalent passes the same timestamp parse
  and freshness conditions. Installed
  `.venv/lib/python3.13/site-packages/jsonschema/_format.py:132–133,395–402`
  explains the missing-checker behavior. The upstream
  [format-validation documentation](https://python-jsonschema.readthedocs.io/en/stable/validate/#validating-formats)
  confirms the optional dependency and silent success behavior.
- **Minimal fix:** Register an explicit strict UTC RFC3339 checker using existing
  stdlib validation, or install a supported format extra and assert at startup
  that `date-time` checking is available. Reject unsupported configuration rather
  than silently omitting the check. Add tests for basic/week-date forms and valid
  fractional UTC timestamps. No schema/SRS relaxation is warranted.
- **Blocks Pi deployment:** **Yes for contract-compliant rollout**; a small
  validation fix is required, independently of hardware.

Other processing checks inspected are sound: exact topic matching, whitelist
before parsing, per-device monotonic buckets, duplicate JSON key/nonfinite token
rejection, schema restrictions on type/range/fields, explicit UUIDv4/variant
checking, lowercase replay keys, identity matching and sensor mapping. Numerical
overflow such as a JSON exponent producing infinity fails the bounded measurement
schema. Boolean measurements are rejected. Unknown devices cannot allocate new
buckets. No SQL string interpolation of node data was found.

## 4. Security Findings

### F-02 — HIGH: empty CA configuration disables mandatory server TLS

- **Classification / location:** Confirmed fail-open configuration defect.
  `src/gateway/config.py:16–21`; `src/gateway/mqtt.py:19–20,73–76`.
- **Explanation:** The loader rejects a false `tls_enabled`, but does not require
  a nonempty CA setting. `configured()` passes an empty CA value to Connection;
  Connection installs an SSL context only under `if ca`. With an empty string,
  the resulting client uses plaintext TCP despite `tls_enabled = true`.
- **Trigger / likelihood:** An operator clears `server_mqtt.ca_cert_path`, for
  example while trying to select system trust. If the destination accepts plain
  MQTT on its configured port, the client sends credentials and telemetry without
  TLS. A genuine TLS-only destination instead fails to connect. This requires
  configuration error; it is not a remotely writable setting in the reviewed VM.
- **Impact:** Credential/telemetry disclosure and loss of server authentication
  on a plaintext endpoint. Root-owned configuration reduces likelihood but does
  not satisfy the mandatory TLS invariant.
- **Evidence:** The complete call path above is deterministic. Normal nonempty
  CA paths use `ssl.create_default_context`, and the saved TLS probe confirms
  CERT_REQUIRED and hostname checking. No insecure live connection was attempted;
  the current valid VM/Pi CA settings are not empty.
- **Minimal fix:** Validate strict boolean TLS settings and a readable, nonempty
  CA file before connecting; make the mandatory server TLS path always construct
  a validating SSL context. If system trust is intended, select it explicitly
  with `create_default_context()` rather than treating an empty path as plaintext.
  Test through `configured()`/Forwarder, including empty CA and wrong hostname.
- **Blocks Pi deployment:** **Yes**, before connecting to a production endpoint.

### F-03 — HIGH: payload memory is unbounded before size and quota enforcement

- **Classification / location:** Confirmed missing resource bound; resulting OOM
  is a code-supported risk, not an attack executed during this audit.
  `src/gateway/__main__.py:15,24–29`;
  `src/gateway/processing.py:89–103`; `scripts/provision.py:36–42`.
- **Explanation:** Queue capacity limits items, not bytes. Paho receives and
  assembles an entire packet before the callback enqueues its payload. Only the
  worker later checks the 2048-byte limit. The actual broker configs omit
  `max_packet_size`, `message_size_limit` and queued-byte limits. The installed
  Mosquitto 2.0.22 defaults impose no small application packet/payload bound.
- **Trigger / likelihood:** A buggy or compromised authorized node publishes
  oversized data on its own permitted topic, especially while forwarding blocks.
  The normal rate limit cannot protect allocation occurring before processing.
- **Impact:** Excessive broker/Python memory, swapping, OOM termination and loss
  of both devices' telemetry. On a 512 MB Pi, even a fraction of the 1000-item
  queue containing large payloads is unsafe. ACL correctness does not prevent it.
- **Evidence:** Live local/server configuration was read without secret values.
  Installed Paho `client.py:3058–3145` assembles incoming bytes before
  `:4099–4144` invokes the callback. The packaged Mosquitto example at
  `.tools/mosquitto/usr/share/doc/mosquitto/examples/mosquitto.conf:98–142`
  documents the installed defaults. The current upstream
  [broker manual](https://mosquitto.org/man/mosquitto-conf-5.html)
  distinguishes full packet and publish payload limits; its newer 2.1 packet
  default must not be assumed for installed 2.0.22.
- **Minimal fix:** Apply explicit broker packet/payload limits compatible with
  2048-byte telemetry and protocol overhead, plus an appropriate broker queued-byte
  budget. Reject oversized messages at callback admission and bound aggregate
  queued bytes. The broker cap is essential because callback checks happen after
  Paho allocation. Retain application validation as defense in depth.
- **Blocks Pi deployment:** **Yes**, before exposing a listener to physical nodes.

### F-04 — MEDIUM: physical node ingress needs an explicit transport trust policy

- **Classification / location:** Conditional deployment risk, not an exposed VM
  network vulnerability. `scripts/provision.py:36–41`;
  `config/common.toml:7–13`; `docs/DEPLOY_PI.md:21–27`.
- **Explanation:** Current node MQTT is plaintext over loopback. The Pi guide
  correctly calls for a node-facing listener, but does not require TLS or document
  an alternative protected transport/trust assumption for that connection.
- **Trigger / likelihood:** Carrying the plaintext listener to a network where
  an adversary can observe or modify node-to-broker traffic. Likelihood depends
  on the actual network, which was not inspected or configured.
- **Impact:** Intercepted node credentials permit publication as that node.
  Obtaining another node's credentials would defeat that identity boundary;
  merely changing a topic or payload while authenticated as node_01 does not.
- **Evidence:** Generated local configuration has no certificate listener;
  application local settings do not enable TLS. The upstream
  [Mosquitto authentication guidance](https://mosquitto.org/man/mosquitto-conf-5.html)
  explicitly warns about username/password interception without encryption.
- **Minimal fix:** Before physical deployment, document the intended ingress
  trust model and configure verified node-to-broker TLS when the link cannot be
  trusted. Keep a separate reviewed loopback processing listener if appropriate.
  Do not assume application schema checks supply transport protection.
- **Blocks Pi deployment:** **Conditional**: blocks use over an untrusted link
  without protection; not a requirement to alter the current loopback VM.

Security controls positively verified by inspection:

- `config/local.acl:1–6` permits each node to write only its own exact topic and
  gateway_local to read only `node/+/data`. `config/server.acl:1–4` separates
  gateway publish and receiver read permissions. Anonymous login is disabled.
- Node_01 publishing to node_02's topic is broker-denied; claiming node_02 in
  its own topic is rejected by `processing.py:116–117`. Choosing a different
  MQTT client ID does not change username-based ACL permissions.
- Actual `.local/`, runtime, log and state directories are 0700. Credential JSON,
  EnvironmentFile, password files and private keys inspected are 0600. Values
  were not printed or copied. Pi's root-owned EnvironmentFile is read by systemd;
  the unprivileged Python service need not read it directly.
- JSONL records selected identifiers and reason codes, not payloads/passwords.
  Connection logs record endpoint/status, not authentication secrets. Reviewed
  historical processing/security evidence showed no credential values.
- Pi's service uses a dedicated account, read-only system filesystem protection,
  restricted writable state/log directories, PrivateTmp and NoNewPrivileges.
  The VM runs all components under one login user for convenience; Pi should
  retain the documented separate service/broker ownership.

Upstream [Paho](https://github.com/eclipse-paho/paho.mqtt.python/security),
[jsonschema](https://github.com/python-jsonschema/jsonschema/security) and
[Mosquitto](https://mosquitto.org/security/) security pages were consulted.
No additional package CVE is asserted solely from a version comparison. This
review is not an exhaustive transitive dependency/OS advisory scan or a
certification that installed versions are vulnerability-free.

## 5. Reliability & Data Integrity Findings

### F-05 — INFO: replay-first acceptance deliberately permits permanent message loss

- **Classification / location:** Documented MVP delivery tradeoff.
  `src/gateway/processing.py:38–42,123–138`;
  `src/gateway/mqtt.py:57–67`; `src/gateway/__main__.py:24–47`;
  `docs/IMPLEMENTATION.md:38–55`.
- **Trigger / likelihood:** Server offline, ambiguous PUBACK timeout, a crash
  between replay commit and publish, full ingress queue, or stopping with queued
  inputs. These are plausible operating conditions, not merely malicious input.
- **Impact:** Some acknowledged node publications can be lost permanently as
  original source messages. Other publications can arrive late or be duplicated.
  An outcome labeled failed/timeout is not proof of non-delivery.
- **Evidence:** Unit `tests/unit/test_processing.py:67–76` explicitly expects
  FORWARD_TIMEOUT followed by REPLAY_DETECTED for the same message. Saved outage
  `evidence/test_AT21_outage_recovery/gateway.summary.json` records 2 accepted,
  1 confirmed and 1 failed. That integration test verifies recovery using a new
  node_02 message, not retransmission of the failed node_01 message.
- **Minimal recommendation:** Keep these semantics explicit and accept them only
  for loss-tolerant telemetry. Do not blindly delete replay claims on timeout:
  the original publish might already have reached the broker. If recoverable
  delivery is required, use the existing SQLite technology for a transactional
  payload/outbox and delivery state, with receiver idempotency and separate tests,
  as the SRS Phase 2 proposes. That is an intentional feature decision.
- **Blocks Pi deployment:** **No for the stated loss-tolerant MVP**; **yes if
  deployment requires eventual delivery of every accepted measurement**.

The specifically requested sequence behaves as follows:

1. Validation/freshness pass and `Replay.claim()` commits `(device, id, expiry)`.
2. Accepted is incremented and ACCEPTED logged; forwarding is then attempted.
3. If server readiness is false, `Connection.publish()` returns FORWARD_FAILED
   without queuing any publish. The replay row is retained. A process crash just
   after commit has the same risk, even before ACCEPTED is logged.
4. Retransmitting the same ID within the configured 600-second default retention
   returns REPLAY_DETECTED while it remains fresh. Once its timestamp becomes
   too old, TIMESTAMP_OUT_OF_WINDOW wins because freshness precedes replay.
5. At replay expiry, the original unchanged payload is already older than the
   120-second freshness window. Expiry therefore does **not** automatically
   recover it. The replay exclusion is temporary; loss of the original measurement
   can be permanent. Replacing its source timestamp would change the measurement
   contract, not constitute transparent recovery.

Timeout behavior differs from an immediate offline failure. Paho retains outgoing
QoS 1 messages in RAM and can retransmit them on reconnect; waiting for publication
does not cancel them. A later PUBACK does not update SimuGW's already-finalized
failed counter. The broker may have received the first copy while its PUBACK was
lost. These conclusions follow from installed Paho `client.py:517–551,1790–1824,
3720–3745` and the absence of an application late-PUBACK reconciliation callback.

Ingress acknowledgement is also separate from processing: default Paho automatic
ACK occurs after enqueue callback return, including a callback that logs/drops
queue overflow (`client.py:4139–4144`). Random client IDs, default clean sessions
and mock broker `persistence false` do not preserve subscriptions/traffic across
process/broker loss. SIGTERM stops the worker loop without draining its queue.
These are additional manifestations of the documented volatile ingress design.
The [Paho client documentation](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html)
explains acknowledgement and session behavior.

Counters correctly separate completed accepted operations into confirmed or
failed. They are process-lifetime counters, not lifetime delivery totals. Queue
drops are outside received/processed counters, so ratios can appear healthy
despite ingress loss. Operators must also observe overload events; a separate
ingress/drop counter would be useful without promising durable delivery.

### F-06 — MEDIUM: startup advertises readiness even when local subscription failed

- **Classification / location:** Confirmed observability/readiness defect.
  `src/gateway/__main__.py:30–32`; `src/gateway/mqtt.py:48–55`;
  `tests/integration/test_acceptance.py:164–178`.
- **Explanation:** `local.start()` returns false when its readiness wait expires,
  but the result is ignored and `outcome: started` is always emitted. Type=simple
  systemd activation does not imply MQTT subscription readiness.
- **Trigger / likelihood:** Incorrect local credentials, unavailable broker or
  denied subscription during startup. Common commissioning/recovery conditions.
- **Impact:** An active/running process with a started event can be unable to
  receive any telemetry indefinitely. A normal disconnect can likewise leave it
  active but disconnected. This is silent relative to a started/active health
  check, although detailed connection failure logs remain available.
- **Evidence:** Unconditional source statements above. AT-22 checks active state
  and searches all historical journal output for a started event, so an earlier
  invocation can satisfy that assertion. The actual reboot baseline also has
  successful traffic/subscription evidence; this finding does not invalidate it.
- **Minimal fix:** Emit ready only after successful SUBACK, expose current
  connected/subscribed state and a degraded state on disconnect, and preserve
  bounded reconnect attempts. Correlate service tests to the current invocation
  and prove fresh traffic. Systemd notify is optional, not necessary for the fix.
- **Blocks Pi deployment:** **Yes for unattended operation relying on current
  active/started health checks**; continuous end-to-end monitoring is a temporary
  operational alternative.

Concurrency and recovery observations:

- SQLite uses parameterized statements, WAL and a composite primary key.
  Transactions prevent two processes claiming an unexpired ID simultaneously.
  The normal single worker avoids cross-thread sqlite3 use. Multiple gateway
  processes are not a supported capacity strategy: their quotas/counters would
  be independent and their summaries/log handling could conflict.
- No automatic deletion of replay storage on startup was found. The recorded
  reboot test proves logical replay persistence for that boot, not SD-card
  corruption or power-failure guarantees.
- SQLite/log/summary write failures propagate out of the processing loop and
  terminate the process; systemd can restart it, but cannot repair full disks or
  broken permissions. Repeated restarts can continue to lose already-ACKed input.
- A single worker waiting up to 10 seconds for PUBACK delays both devices. Tokens
  are evaluated at dequeue time, so separate token buckets do not imply fair
  ingress scheduling or resource isolation. At persistent 10-second waits, new
  publish attempts progress at at most about 0.1/s until timeout/disconnect state
  changes; backlog, expiry and drops can occur even at otherwise-valid rates.
  A cheap admission policy and an outage circuit breaker are preferable to a
  large thread pool if measurements show this matters on Pi.

## 6. Resource Efficiency Findings

### F-07 — MEDIUM: application JSONL has no size or retention limit

- **Classification / location:** Confirmed missing disk bound; disk exhaustion
  was not reproduced. `src/gateway/processing.py:57–59,79–80,125–138`;
  `config/common.toml:41–43`; `docs/DEPLOY_PI.md:43–45`.
- **Trigger / likelihood:** Sustained normal operation, or a node generating
  rejected traffic. The bucket limits successful processing, but every processed
  rate rejection still produces a log entry.
- **Impact:** Eventual log filesystem exhaustion, forwarding interruption on
  logging/storage errors and excessive SD-card writes. At 10 accepted messages/s,
  two approximately 200-byte events per message alone imply roughly 346 MB/day;
  this is an illustrative calculation, not a measured Pi growth rate. Hostile
  rejection traffic is not bounded to 10 log entries/s.
- **Evidence:** Append-only line-buffered file, no rotation/retention setting or
  installed application rotation mechanism identified in the project. The Pi
  guide asks to confirm rotation, but supplies no policy. Journald retention
  does not rotate this separate application file.
- **Minimal fix:** Supply bounded rotation/retention and a disk budget. Prefer a
  small rotating handler or use structured journald logging consistently. If
  external rename rotation is chosen, reopen/watch the file; the existing open
  descriptor otherwise continues writing the renamed inode. Aggregate repetitive
  overload/rejection events while retaining exact counters.
- **Blocks Pi deployment:** **Yes for continuous unattended operation** until a
  tested bounded retention mechanism is in place.

### F-08 — LOW: avoidable per-message writes and replay-table scans

- **Classification / location:** Confirmed implementation cost; actual Pi
  bottleneck/SD lifetime is unmeasured.
  `src/gateway/processing.py:35,38–42,79–80`;
  `src/gateway/__main__.py:40–43`.
- **Trigger / likelihood:** Sustained accepted or rejected traffic.
- **Impact:** Each processed input rewrites/renames the complete summary file.
  Each replay claim performs expiry DELETE and a commit; expiry has no index.
  At a steady aggregate 10 accepted/s, that entails 864,000 summary
  replacements and replay-claim transactions/day; rejected inputs add more
  summaries. It is not a corresponding
  measurement of physical flash writes. At steady state the default replay table
  is around 6,000 live rows plus burst allowance, making the scan bounded in
  practice but avoidable on a small device.
- **Evidence:** Source operations above; no batching/throttling exists. The VM
  benchmark does not isolate SD-card write behavior.
- **Minimal fix:** Throttle summaries to a short interval and flush at shutdown;
  index expiry or clean periodically without weakening replay retention. Keep
  durable claim semantics; do not disable synchronous safety simply to improve
  benchmark numbers. Measure before additional optimization.
- **Blocks Pi deployment:** **No**, provided expected-rate Pi/storage measurements
  meet the deployment budget.

Resource positives and limits:

- No unbounded per-device bucket creation; diagnostic latency history is trimmed
  from 10,001 entries by 5,000. No growing application thread-per-message pattern
  was found. Whole payload buffering remains the important exception (F-03).
- jsonschema validator/schema are created once per Processor. Work per valid
  telemetry is small, and payload/schema bounds limit normal parsing cost.
- Saved stress evidence covers two publishers, 30 messages each at 2, 5 and
  30 messages/s/device. VM peak sampled processing RSS was 33,208–33,244 KiB;
  CPU was 0.53–6.91% of one VM core. At 30/device/s, 28 messages were accepted
  and confirmed, 32 rate-rejected, zero forward failures. These short runs do not
  prove sustained memory/disk stability or Pi throughput.
- The mock receiver's `seen` set grows indefinitely (`scripts/receiver.py:9–15`),
  but it is a testing tool, not part of the Pi processing service. Do not deploy
  it as an unbounded long-running production consumer.

## 7. Raspberry Pi Deployment Compatibility

No ARM-specific incompatibility was found in the application logic itself.
Python 3.13 stdlib APIs, MQTT 3.1.1, Paho callback API v2 and SQLite are suitable
design choices. ARM installation and performance remain unexecuted. The Zero 2W
has a 64-bit Cortex-A53 and 512 MB RAM according to the
[official hardware specification](https://www.raspberrypi.com/products/raspberry-pi-zero-2-w/),
so byte bounds and total service memory are material.

| Component | Assessment and deployment requirement |
|---|---|
| Python | Recreate a native ARM64 venv. Do not copy VM binaries. AT-25 hardcodes exactly 3.13.5 (`tests/unit/test_environment.py:5`); the guide already acknowledges supported distro patch versions may differ. Validate the actual supported patch without treating a version assertion as an application failure. |
| Dependencies | requirements.lock pins exercised versions but is not a per-platform artifact/hash lock. Confirm native ARM64 wheels/buildability, especially rpds-py's native extension; no ARM install was performed. pytest and its tooling can be omitted from runtime as documented. |
| Broker | Use Debian's native broker and separately reviewed password/ACL files. VM fallback packages/library paths are not Pi deployment assets. Preserve broker readability after root-owned installation; root-only 0600 ACL copies are insufficient unless ownership/access is adjusted for the broker. |
| Paths | config loader opens common config and schema relative to the working directory. The Pi unit correctly uses `/opt/simugw`; invoking elsewhere requires changing directory. State/log/CA overrides are absolute. |
| Service sandbox | StateDirectory/LogsDirectory and writable exceptions match Pi paths. Root owns code; simugw owns writable state/logs. Use a distro-based interpreter accessible outside protected home directories. ProtectHome can block a venv referring to an interpreter stored in a user's home. |
| Ordering | Pi unit orders after mosquitto but only Wants network-online; it does not itself start a disabled mosquitto.service. Explicitly enable the reviewed local broker. After ordering is not listener readiness; reconnects and F-06 health handling still matter. |
| Production endpoint | Replace the intentionally invalid DNS name and test trust/credentials; SAN must match the selected server name. Missing/unreadable nonempty CA fails startup as expected; empty CA has F-02's different unsafe behavior. |
| Physical ingress | Loopback cannot serve physical ESP32s. Listener ownership, protected transport and reachability must be reviewed independently (F-04); no AP/router/network changes were made. |
| Time | Pi and node synchronization must precede dependable freshness checks. Wall-clock jumps affect freshness and replay expiry; forward jumps can purge history, backward jumps can prolong retention. No secure-time guarantee exists. |
| Hardware | Verify real SD storage latency/durability, memory headroom including brokers/OS, power-loss recovery, sustained rates, native TLS, and actual Pi boot/shutdown. VM reboot PASS cannot establish these. |

### F-09 — LOW: testbed provisioning is neither standalone-safe nor resumable

- **Classification / location:** Confirmed setup-path defects; not a defect in
  the already-provisioned running gateway.
  `scripts/provision.py:9–24`; `docs/DEPLOY_PI.md:47–50`.
- **Trigger / likelihood:** Following the standalone Debian testbed recipe on a
  clean checkout with no `.local/`, or encountering failure after credential
  generation, such as a missing mosquitto_passwd/OpenSSL command.
- **Impact:** `runtime.mkdir()` lacks `parents=True`, so the clean recipe fails
  without its parent. Credentials are written before other artifacts; any later
  failure causes subsequent invocations to refuse as already provisioned, while
  bootstrap only tests for credential-file existence. Manual recovery is then
  required and files may be incomplete.
- **Evidence:** The relevant ordering and guard are explicit in source.
  `scripts/bootstrap.sh:8,31` supplies the parent only when bootstrap is used.
  `provision.py:18` also fixes an x86 library path; native distro binaries can
  work, but that fallback is not an ARM implementation.
- **Minimal fix:** Create protected parents, check prerequisites, stage all
  artifacts and mark completion only after verifying the complete set. Preserve
  existing secrets on retries and explicitly diagnose partial runtimes.
- **Blocks Pi deployment:** **No** for the separately documented manual production
  procedure; fix before claiming reproducible fresh ARM testbed provisioning.

## 8. Test Coverage Gaps

The existing tests exercise real brokers, validate end-to-end outcomes and retain
useful evidence. They provide a strong functional baseline. They do not establish
all validation boundaries, resource safety or durability. All suggestions below
are **NOT RUN in this audit** and should use isolated brokers/storage in later
authorized work.

| Area | Existing evidence | Meaningful missing verification |
|---|---|---|
| Identity/auth/ACL | Local anonymous/wrong/unknown user rejection; node_01 cross-topic denial; node read denial; server gateway/receiver role separation. | Exercise server anonymous/wrong credentials too; correlate ACL denial with a new event/client rather than a two-minute historical substring (`test_acceptance.py:46–47`). Preserve end-to-end no-delivery assertions. |
| JSON and sensor contract | Duplicate keys, UTF errors, NaN/Infinity, several types, extra/missing fields, out-of-range value and sensor mismatch. | Require the active timestamp checker and reject basic/week-date forms (F-01). Parameterize exact min/max and just-outside measurements, plus 2048/2049-byte and freshness -120/+30-second boundaries using fake wall time. Current tests do not systematically cover these endpoints. |
| Rate/quota | Fake-clock burst/refill test, separate node buckets, broker burst and short stress. | Show malformed payloads consume quota; sustained asymmetric traffic/blocked forwarding must not hide drops or starve the other node. This is stronger than merely verifying two independent bucket objects. |
| TLS | Real good CA, bad CA through Connection, good hostname and wrong hostname with raw SSLContext. | Test mandatory TLS through the actual config/Forwarder path with empty CA and wrong hostname. Existing raw-context hostname tests do not catch F-02. |
| Outage/PUBACK | Immediate offline failure, later new-message recovery, stub timeout then replay rejection. | Delayed/lost PUBACK with reconnect; observe a late publish and explicitly reconcile expected receiver IDs versus timeout counters. Test process interruption between claim and publish, then identical original-payload retry. |
| Ingress/resources | 60 short messages per stress rate; sampled worker CPU/RSS. | Verify configured packet/byte caps and full-queue accounting with controlled isolated admission tests. Add a bounded soak with log rotation and total service RSS/disk growth. Current runs neither fill the 1000-item queue nor stress large packets. |
| Persistence/shutdown | Normal restart and actual VM reboot with saved replay state. | Controlled stop with pending inputs; read-only/full/log-write failure and locked/corrupt temporary SQLite; clock jumps with fake time. Assert explicit failure/degraded outcomes and never reset replay state silently. No live disk exhaustion is appropriate. |
| Data integrity | Valid-message source fields preserved; short stress asserts counts/balances. | In multi-message runs compare accepted and received identity multisets/source fields, not only totals. Equal counts alone can miss one missing ID balanced by a duplicate. Reboot probes already retain QoS/retain fields; integration Harness discards them (`tests/conftest.py:45`). |
| Service readiness | AT-22 restarts/PID/active check; separate reboot smoke. | Require current-invocation SUBACK and fresh forwarded traffic; local-offline/wrong-password starts must not advertise ready (F-06). Exercise the actual native Pi unit separately. |

### F-10 — LOW: generated regression reports contain obsolete boot conclusions

- **Classification / location:** Confirmed reporting/maintainability defect.
  `scripts/report.py:47–48`;
  `docs/IMPLEMENTATION_REPORT.md:112–114` and historical REFACTOR remaining issues.
- **Trigger / likelihood:** Every report regeneration writes the same NOT RUN /
  no-rollback / no-guaranteed-boot paragraph, even after successful reboot testing.
- **Impact:** Readers can incorrectly infer that boot recovery remains untested
  or that the approved linger setup is absent. This does not change actual
  service operation or invalidate passing test assertions.
- **Evidence:** The retained regression `test-results.md` has the boilerplate;
  `docs/REBOOT_TEST.md:151–171,247–248` and post `results.json` prove completion.
  The final reboot report already explains which evidence supersedes that text.
- **Minimal fix:** Have generated reports state the suite's process-restart scope
  and link the separate dated reboot report, without hardcoded claims about
  current host approval/linger state. Keep historical reports clearly historical.
- **Blocks Pi deployment:** **No**.

## 9. Findings Summary Table

| ID | Severity | Finding | Evidence class | Blocks Pi deployment? |
|---|---|---|---|---|
| F-01 | MEDIUM | Missing active RFC3339 checker | Confirmed with read-only in-memory validation | Yes: contract compliance |
| F-02 | HIGH | Empty CA silently selects plaintext | Confirmed source path; current CA is valid | Yes |
| F-03 | HIGH | No payload-byte bound before receive/queue | Confirmed missing bounds; OOM impact inferred | Yes |
| F-04 | MEDIUM | Node ingress transport trust unspecified for physical use | Conditional deployment risk | On untrusted links |
| F-05 | INFO | Replay-first/volatile delivery can lose messages | Documented and tested design tradeoff | Only if eventual delivery is required |
| F-06 | MEDIUM | Started/active can mask missing subscription | Confirmed source/test weakness | For unattended active/started-only monitoring |
| F-07 | MEDIUM | Application log disk growth is unbounded | Confirmed missing retention; exhaustion not induced | For continuous unattended use |
| F-08 | LOW | Per-message summary/SQLite I/O cost | Confirmed operations; Pi impact unmeasured | No, subject to measurement |
| F-09 | LOW | Fresh/partial provisioning cannot complete reliably | Confirmed source setup paths | For reproducible ARM testbed claim only |
| F-10 | LOW | Generated boot evidence narrative is obsolete | Confirmed report/source mismatch | No |

Counts: **CRITICAL 0; HIGH 2; MEDIUM 4; LOW 3; INFO 1.**

## 10. Recommended Fix Priority

1. **Before any production MQTT connection:** close F-02 and verify mandatory TLS
   through real config/Forwarder construction. Retain hostname and certificate
   verification. Never work around certificate failures by disabling either.
2. **Before physical node exposure:** close F-03 with broker and application byte
   bounds; settle F-04's transport trust/protection. An exact ACL alone does not
   constrain an authorized node's resource consumption.
3. **Before unattended rollout:** fix F-01's timestamp contract, provide tested
   bounded logs for F-07, and fix F-06 readiness reporting or provide independent
   continuous end-to-end health monitoring. Rerun relevant isolated tests and the
   full regression after those separately authorized changes.
4. **Commissioning gate:** build natively on Debian ARM64, use real CA/credentials,
   verify broker file access and service boot ordering, synchronize clocks, and
   measure sustained normal/asymmetric traffic, total memory and SD writes.
5. **Delivery decision:** explicitly accept F-05's loss/duplicate semantics for
   this MVP. If that is unacceptable, implement/test a SQLite outbox as a separate
   scope before production; changing a failed-ID cache entry alone is unsafe.
6. **Can defer:** F-08 write/expiry optimization after measurement, F-09 setup
   robustness where manual provisioning is used, and F-10 report cleanup. No new
   framework, external queue, distributed database or broad rewrite is needed.

## 11. Deployment Readiness Assessment

**NOT READY.** The working VM baseline is preserved, and no need to replace its
basic architecture was found. However, mandatory TLS can currently become
plaintext through an accepted configuration, and a node allowed by the existing
ACL can send data whose memory cost is not constrained by the advertised
2048-byte limit. Those are concrete blockers before a 512 MB gateway is exposed
to physical publishers. Timestamp format enforcement and long-running readiness/
disk controls also need the conditions above satisfied.

This verdict does not declare the 50 passing regression tests incorrect. They
cover different cases and deliberately accept loss-tolerant outage semantics.
Nor does it require an outbox for the current SRS MVP. Deployment becomes
reasonable after the identified blockers are fixed, required checks pass on the
actual native ARM64 environment, and the operator accepts the documented delivery
and time-synchronization limitations.

No fixes or disruptive tests were carried out to obtain this assessment. The
only authored change from this audit is `docs/AUDIT.md`.
Before/after report-generation SHA256 comparisons matched all 42 pre-existing
authored project files checked (including source, configurations, scripts, tests,
existing documentation and dependency manifests). The three service PIDs and
invocation IDs were unchanged at the final read-only check; all remained
active/running with NRestarts=0. These preservation checks were inspected in the
audit session and did not create another report or evidence directory.
