# Milestone 02 — SimuGW → DATN-Server integration

Executed on 2026-11-15, approximately 16:51–17:02 UTC, in the existing Ubuntu VMware guest. **Integration is active and all six phases PASS.** No permission blockers or application compatibility defects were found.

| Phase | Result | Executed evidence |
| --- | --- | --- |
| 1. Inspection | PASS | Read SimuGW SRS (including annexes), README, config loader, launcher, processing/MQTT/logging code, ACLs and units; read DATN-Server README, SERVER_INTERFACE, Compose, consumer/storage and Grafana query tests. Both baseline stacks healthy. |
| 2. Safe configuration | PASS | Protected backup, manifest and online SQLite snapshot; separate integration TOML, CA copy, credential file and processing-only systemd drop-in. Original files still match backup hashes. |
| 3. End-to-end | PASS | Existing mock publishers plus full BME280/ENS160 samples; 20 accepted messages captured over MQTT and persisted as 118 Influx field rows. All 17 actual Grafana panel queries returned data. |
| 4. Edge security | PASS | 26 gateway rejections; six refused authentication attempts; local and Server ACL isolation; TLS negative tests; case-insensitive replay and downstream duplicate checks. Rejected unique IDs absent from Influx. |
| 5. Reliability | PASS | Processing restart retained replay protection; upstream broker restart recovered in 6.662 s; original mock brokers stayed running; rollback to mock profile and restoration of integration rehearsed successfully. |
| 6. Report | PASS | This report, reproducible live verification script, raw telemetry/database/query evidence and exact rollback procedure. |

## Architecture and configuration

```text
scripts.node / bounded test publishers (node_01 BME280, node_02 ENS160)
  → SimuGW Mosquitto 127.0.0.1:1883 (per-device password + ACL)
  → simugw-processing.service (validation, quota, timestamps, SQLite replay)
  → DATN-Server Mosquitto 127.0.0.1:8884 → container TLS port 8883
  → existing Python Consumer → existing InfluxDB telemetry bucket
  → provisioned Grafana dashboard http://localhost:3000/d/iot-thesis

Original SimuGW TLS mock broker remains available on 127.0.0.1:8883.
```

SimuGW's actual loader merges `config/common.toml` with the file passed to `--config`; the environment file does **not** select the endpoint. `scripts/run.sh` sources `.local/runtime/gateway.env` before launching Python. Setting the existing `GW_SERVER_MQTT_*` names in systemd alone would therefore be overwritten by that launcher. The integration profile uses distinct `DATN_MQTT_USERNAME` / `DATN_MQTT_PASSWORD` names, loaded from a separate systemd `EnvironmentFile`. Original mock credentials remain usable.

New `SimuGW/config/datn-server.toml` sets host `127.0.0.1`, port `8884`, mandatory TLS, CA-file trust, `.local/runtime/datn-server-ca.crt`, and those two credential variable names. Topic `gateway/forward`, MQTT 3.1.1, QoS 1, retain=false, local broker, device whitelist, sensor assignments, freshness windows, rate policy and replay SQLite path inherit the original defaults. Integration logs use `.local/logs/integration-gateway.jsonl`; original simulation logs are preserved.

The public CA was copied byte-for-byte from `DATN-Server/secrets/ca.crt`. The existing gateway password was read from `DATN-Server/secrets/gateway_password` and written directly into a mode-0600 environment file under the existing mode-0700 runtime directory. It was never printed or passed as a command-line argument. The account is the existing `gateway` publish-only role. No Server password, certificate, ACL, code, Compose setting or dashboard was modified.

Active drop-in: `/home/shazy/.config/systemd/user/simugw-processing.service.d/20-datn-server.conf`:

```ini
[Service]
EnvironmentFile=/home/shazy/DATN_VMware/SimuGW/.local/runtime/datn-server.env
ExecStart=
ExecStart=/home/shazy/DATN_VMware/SimuGW/scripts/run.sh --config config/datn-server.toml
```

The base service's working directory, Restart policy, NoNewPrivileges, PrivateTmp and UMask=0077 remain in effect. The public profile and script contain no passwords. All secrets, state, logs and evidence remain under ignored `.local/` or the Server's already ignored `secrets/`. SimuGW currently has no `.git` directory; DATN-Server's Git status is clean.

## Files and backup

Authored additions/edits:

| Path relative to `/home/shazy/DATN_VMware` | Change |
| --- | --- |
| `SimuGW/config/datn-server.toml` | Added integration override without secrets. |
| `SimuGW/scripts/verify-datn-integration.py` | Added bounded live verification using existing mock payload generator and publisher CLI. |
| `SimuGW/README.md` | Added integration run/report pointers. |
| `SimuGW/docs/INTEGRATION_REPORT.md` | Added pointer to this workspace report. |
| `docs/INTEGRATION_REPORT.md` | This report. |

Local operational additions: `.local/runtime/datn-server.env` (0600), `.local/runtime/datn-server-ca.crt` (0600), `.local/systemd/datn-server/20-datn-server.conf`, and the installed user-service drop-in above. Generated additions include integration logs/summary, evidence, unit test results and backup files. Normal processing updates the existing replay SQLite database; no state was reset.

Recoverable backup: `SimuGW/.local/backups/milestone02-20261115T165308Z/` (0700). It contains original common/VM TOML, launcher, original gateway environment and credential JSON, both generated broker configs, base processing service, baseline service/Compose/consumer snapshots, summary, and an online SQLite backup of replay state. `manifest.json` records SHA256 hashes. All original configuration/credential/broker files and the base service still match their backup hashes. The original summary naturally changes when processing restarts.

No Docker volumes were deleted, replaced or reset. The Consumer, InfluxDB and Grafana containers were never stopped or restarted. The same Server broker container was restarted once for reconnect verification. Both mock brokers retained their original PIDs: local **1710**, mock TLS **1714**. Gateway processing was restarted only to apply configuration, test persistent replay, rehearse rollback, and restore integration. `NRestarts=0` on all SimuGW services at the final check (no automatic crash restarts).

## Commands and evidence

Primary executed commands, from their respective project directories:

```bash
# SimuGW inspection and baseline
systemctl --user cat simugw-local simugw-server simugw-processing
systemctl --user show simugw-local simugw-server simugw-processing \
  -p Id -p MainPID -p NRestarts -p ActiveState -p ExecMainStartTimestamp
ss -lntp
.venv/bin/python --version
.venv/bin/python -m pip check

# Gateway unit regression checks: 62 passed
PYTHONPATH=src PYTHONPYCACHEPREFIX="$PWD/.local/cache/python" \
  .venv/bin/python -m pytest -q tests/unit --tb=short \
  --basetemp=.local/test-runs/m02-unit --junitxml=.local/reports/m02-unit.xml

# After writing the separate profile/environment/CA/drop-in with Python
systemctl --user daemon-reload
systemctl --user restart simugw-processing

# Complete bounded live checks: 30 passed
PYTHONPATH=src PYTHONPYCACHEPREFIX="$PWD/.local/cache/python" \
  .venv/bin/python scripts/verify-datn-integration.py

# DATN-Server inspection and checks
docker compose ps
docker compose exec -T consumer python -m server.status
docker compose config --quiet
git status --porcelain
openssl x509 -in secrets/broker.crt -noout -dates -ext subjectAltName
# Performed once inside the live verifier, with test publishers paused:
docker compose restart mosquitto
```

File installation/backup used Python `shutil.copy2`, exclusive mode-0600 environment creation, and `sqlite3.Connection.backup` against a read-only connection to the live replay database. No provisioning script was rerun and no credentials were regenerated. The verifier invokes `scripts.node --device <node> --seed <fresh seed> --count 1 --rate 5` for each existing mock publisher. Its exact subprocess argument list is recorded in `result.json`, without secret values. An initial verifier launch failed on its `scripts.node` import before sending traffic; the script's repository import path was corrected, and the complete live run then passed.

Evidence directory: **`SimuGW/.local/reports/milestone02-20261115T165653Z/`**.

| Artifact | Contents |
| --- | --- |
| `result.json` | Thirty live PASS checks, counters and executed subprocess commands. |
| `source-messages.json`, `node-attempts.json` | Fresh source payloads and controlled test attempts. The two CLI attempts are represented in source/capture evidence. |
| `forwarded-mqtt.json` | Actual Server subscription capture, including QoS/retain flags and two deliberate direct Server duplicates. |
| `baseline-influx.json`, `stored-influx.json` | Actual Influx query rows before testing and rows for the 20 new stored IDs. |
| `grafana-query-results.json` | Actual `/api/ds/query` responses for every provisioned dashboard panel. |
| `gateway-events.json` | Per-message and aggregated rejection records, spanning the processing restart. |
| `baseline-consumer.json`, `final-consumer.json` | Delivered 6 → 26; pending=0, quarantined=0. |
| `baseline-compose.json`, `final-compose.json` | Container identity/health evidence. |
| `gateway-journal.log`, `local-broker.log`, `server-broker.log`, `consumer.log`, `log-verification.json` | Connection, rejection, ACL, storage and duplicate evidence; password/token scan passed before saving. |
| `rollback-rehearsal.json` | Successful switch to original mock endpoint and back, without restarting either mock broker. |

Gateway unit JUnit results: `SimuGW/.local/reports/m02-unit.xml` — **62 passed**. Python runtime: **3.13.5**; pip dependency check passed. The existing full stress/outage suites were not rerun; this milestone used targeted unit checks and the bounded live integration checks above.

## Actual results and counting

| Observation | Actual result |
| --- | --- |
| Node publish attempts | **47**: two existing CLI publishes and 45 recorded controlled attempts. |
| Local broker ACL rejection | **1** cross-device publish denied before Gateway ingress; broker `Denied PUBLISH` log confirmed. |
| Gateway received | **46**, reconstructed from the run's JSONL events across process restarts. |
| Gateway accepted / confirmed forwarded / forward failures | **20 / 20 / 0**. |
| Gateway rejected | **26**, detailed below. |
| New unique messages actually stored | **20**, verified by ID, readings, event time, metadata and exact field set. |
| New Influx field rows | **118**: the existing node_01 CLI publishes one sensor field, giving four rows including metadata; the other 19 messages have three readings plus three metadata fields, giving 114 rows. These are 20 message points, not 118 MQTT messages. |
| Original persistent data | **6 messages / 36 field rows**, all canonical values/time/tags unchanged. Final total: **26 messages / 154 field rows**. |
| Consumer persistence / readiness | Delivered **26**, pending **0**, quarantined **0**, MQTT ready; no consumer validation rejections or write retries. |
| Direct Server duplicate tests | **2** extra publications with uppercase UUID and altered reading; two `DUPLICATE` logs; first reading/metadata retained, no additional stored point. These are excluded from Gateway ingress counts. |
| Server consumer write ACL test | **1** forbidden publication, absent from authorized capture and Influx. Separate from Node and Gateway counts. |
| Authentication refusals | **6**: anonymous, wrong password and unknown account at each broker. Separate from message counts. |
| Grafana | **17/17** provisioned panel queries returned nonempty frames; six latest sensor stats equal actual stored values. |

Gateway rejection counts: `DEVICE_ID_MISMATCH=1`, `INVALID_JSON=4` (malformed, duplicate key, NaN, Infinity), `SCHEMA_INVALID=5` (missing field, numeric string, out of range, boolean, extra field), `SENSOR_FIELDS_NOT_ALLOWED=1`, `PAYLOAD_TOO_LARGE=1`, `TIMESTAMP_OUT_OF_WINDOW=2` (180 seconds stale / 90 seconds future), `REPLAY_DETECTED=2` (before and after restart), `RATE_LIMIT_EXCEEDED=10`. Total **26**.

The rate test sent exactly **20** node_01 messages in one bounded burst: **10 accepted / 10 rejected**. A simultaneous node_02 sample was accepted, proving independent device quotas. Logged burst-test elapsed time including observation was **0.348 s**. No unbounded load ran. All **26 unique IDs expected to be entirely absent** (14 invalid source IDs, ten rate-denied IDs, local ACL-denied ID and Server ACL-denied ID) were absent from Influx. The two replay attempts intentionally reuse an already stored ID; that ID still has only its original point. Malformed, oversized and throttled messages may omit IDs in Gateway logs by design; source attempts, acceptance IDs and the database query establish their absence.

The exact forwarded envelope was checked for every accepted ID: **`gateway_id`, `device_id`, `message_id`, `timestamp`, `processed_at`, `measurements`**, with no seventh field. Source values and measurement names were unchanged; `processed_at` was Gateway metadata. Every capture used QoS 1 and retain=false. Influx rows preserved the source event time, original timestamp/message ID strings, encoded Gateway ID and measurements. Examples: BME280 ID `2017b303-6935-424c-b848-eaea21ddb759` stored 26.4 °C / 61.5 % / 1008.2 hPa; ENS160 ID `eddb6fc0-4fba-48c3-b941-0450cbcd3ed7` stored AQI 2 / TVOC 140 ppb / eCO₂ 710 ppm. Confirmation was based on database reads and 20 `STORED` logs, beyond MQTT PUBACK.

## TLS, access control and recovery

The actual upstream TLS handshake negotiated **TLSv1.3 / TLS_AES_256_GCM_SHA384**. Python's context retained `CERT_REQUIRED` and `check_hostname=True`. The deployed certificate SAN includes IP **127.0.0.1**, and its validity is 2026-11-14 19:19:24 UTC through 2027-11-14 19:19:24 UTC. The CA copy hash matched the Server CA. Both untrusted CA and wrong hostname connections raised `SSLCertVerificationError`. No insecure mode or plaintext fallback was used.

Node credentials remained constrained to their own publish topics. A node subscribed to the ingress wildcard received zero other-device samples. At the Server, Gateway subscribed to its publish topic received zero samples and consumer-role publishing delivered zero samples. Server ACL rejection is established by authorized observer silence and database absence; its default broker log level does not emit `Denied PUBLISH` for this probe. Gateway structured security events include timestamp, device/message ID where available, outcome, reason and latency; rate events aggregate counts accurately. Gateway and collected broker/consumer logs were scanned against live password/token values with no matches.

Processing restart rejected the same UUID in uppercase using the retained SQLite replay state. During the Server broker restart, test publishers paused. Gateway logged an upstream disconnect at **16:57:09.125 UTC**, reconnected automatically without changing its PID or the local broker PID, and stored a fresh post-reconnect node_02 sample (`0ef59f2a-8c0d-4f1a-926b-255f2ef477e9`). All four Server services were healthy afterwards. Rollback rehearsal restored the original mock profile, verified a live TLS connection on port 8883 and Gateway ready status, then reapplied the integration drop-in and verified ready status on the real endpoint. Original mock publisher authentication and receiver SUBACK on 8883 also passed independently.

## Exact rollback

These commands restore the original simulation endpoint without touching telemetry, replay state, Server services, broker credentials or volumes. The configuration and launcher remain original, so removing the one drop-in is sufficient. Stop external test publishers before switching destinations.

```bash
cd /home/shazy/DATN_VMware/SimuGW
mkdir -p .local/rollback
mv /home/shazy/.config/systemd/user/simugw-processing.service.d/20-datn-server.conf \
  .local/rollback/20-datn-server.conf.disabled
systemctl --user daemon-reload
systemctl --user restart simugw-processing
systemctl --user is-active simugw-local simugw-server simugw-processing
cat .local/logs/gateway.summary.json
journalctl --user -u simugw-processing -n 8 --no-pager
# Expect ready and successful Server connection to 127.0.0.1:8883.
```

To re-enable this integration:

```bash
cd /home/shazy/DATN_VMware/SimuGW
mkdir -p /home/shazy/.config/systemd/user/simugw-processing.service.d
install -m 600 .local/systemd/datn-server/20-datn-server.conf \
  /home/shazy/.config/systemd/user/simugw-processing.service.d/20-datn-server.conf
systemctl --user daemon-reload
systemctl --user restart simugw-processing
cat .local/logs/integration-gateway.summary.json
# Expect ready; journal connection endpoint is 127.0.0.1:8884.
```

Protected backup is at `/home/shazy/DATN_VMware/SimuGW/.local/backups/milestone02-20261115T165308Z/`. Its `manifest.json` permits recovery/checking of original files if they are accidentally edited later. Do **not** restore its historical replay SQLite snapshot as routine rollback: doing so would discard newer security claims. Retain all database volumes and test records. Rollback leaves the integration assets available for reactivation; they contain either protected secrets or public configuration.

## Limitations and recommendations before Pi Zero 2W

- Reconnect was tested without sending telemetry during the brief outage. SimuGW still has no durable outbox: replay claims precede forwarding; outage-time accepts can be lost, and retrying the same UUID can be rejected. Add and test durable store-and-forward before relying on delivery through network/power failures. QoS 1 is not exactly-once storage.
- The gateway's live summary resets on process restart. The report totals come from preserved JSONL events; after rollback rehearsal the active summary starts at zero. No telemetry or security logs were erased.
- This verified application data flow in an x86 VM, not physical BME280/ENS160 hardware, Wi-Fi AP/STA, Pi performance, boot recovery or abrupt power loss. No VM reboot, Influx outage or physical-device test ran.
- The copied CA and gateway secret need coordinated refresh after Server rotation. Never copy Server private keys to the Pi. Provision a distinct Gateway identity/least-privilege credentials for physical deployment; keep the environment file mode 0600 and runtime directory 0700.
- Replace loopback with the reachable Server address, bind the Server MQTT listener deliberately, and issue a broker certificate with the real DNS/IP SAN while preserving hostname validation. Keep Influx unexposed and scope firewall access. Use the existing Pi deployment guide for Python 3.13 and systemd setup.
- Establish trusted clock synchronization on Pi and nodes before enforcing the 120-second past / 30-second future windows. Run bounded hardware smoke tests for both sensor payloads and verify durable database writes and Grafana queries again.
- Measure RAM, CPU, storage writes and replay-cache behavior on Pi Zero 2W; validate clock recovery, reconnect and controlled power-loss behavior. The VM burst result is not a Pi benchmark.
- Monitor disk usage, consumer pending/quarantine counts, certificate expiry and source freshness. Server dedup keys and UUID-tag cardinality grow with accepted telemetry. Review retention, durable backups and supported image versions/security patches before wider deployment.
- Grafana was verified through its provisioned datasource and all real panel query APIs; browser rendering was not manually inspected. Use a suitable event-time range to view the retained test samples. No continuous mock publisher was left running.

There are **no unresolved blockers** for this milestone. The active integration remains configured; both mock brokers remain available; all existing persistent data is preserved.
