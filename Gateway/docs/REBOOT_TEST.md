# VM reboot and Gateway service recovery test

Status: **PASS — post-reboot validation and full 50-test regression completed**.
Initial inspection: 2026-11-11 WIB (2026-11-10 UTC).
Final regression: 2026-11-11 03:23–03:24 WIB (2026-11-10 20:23–20:24 UTC).
Project: `/home/shazy/DATN_VMware/SimuGW`.

## 1. Initial service configuration

Read AGENTS.md, README.md, all of SRS.md including its original execution-task
annex, IMPLEMENTATION.md, IMPLEMENTATION_REPORT.md, REFACTOR.md and DEPLOY_PI.md.
This test exercises SRS AT-01/02/03/04/05/07–16/19/22/25 as applicable; the
unchanged full suite provides the complete AT-01 through AT-25 regression.

| Service | Initial status | Installed unit | Command |
|---|---|---|---|
| simugw-local | enabled, active/running | `~/.config/systemd/user/simugw-local.service` | `scripts/broker.sh local` |
| simugw-server | enabled, active/running | `~/.config/systemd/user/simugw-server.service` | `scripts/broker.sh server` |
| simugw-processing | enabled, active/running | `~/.config/systemd/user/simugw-processing.service` | `scripts/run.sh` |

All three use Type=simple, Restart=on-failure, RestartSec=2, the absolute project
working directory, NoNewPrivileges=true, PrivateTmp=true, UMask=0077 and
WantedBy=default.target. Processing has both After= and Wants= for both brokers.
They run as shazy (UID 1000); initial NRestarts=0 for all three.

Observed Ubuntu 26.04.1 LTS, VMware, kernel 7.0.0-42-generic, system Python
3.14.4, isolated application Python 3.13.5, Mosquitto 2.0.22, Paho 2.2.0 and
jsonschema 4.26.0. `pip check`: no broken requirements. No dependencies installed.

Local broker listens only at 127.0.0.1:1883; the separate TLS broker listens only
at 127.0.0.1:8883. Anonymous access is disabled and separate password/ACL files
are configured. Credentials, environment file and private keys are 0600 inside
0700 `.local/runtime/`. Credentials were inspected without recording their values.
CA/leaf verification succeeds for IP 127.0.0.1; SAN also includes localhost;
the leaf is valid from 2026-11-09 until 2027-11-09. Runtime, logs, scripts, isolated
Python interpreter and SQLite state resolve on the guest's ext4 root filesystem.

## 2. Boot-startup analysis

Initial `loginctl show-user shazy -p Linger`: **Linger=no**. The linger directory
has no shazy entry. Enabled user services alone do not establish unattended boot.
The current boot journal provides direct evidence of startup after login:

| Event | Seconds since boot |
|---|---:|
| First shazy user login (gdm-password, Wayland) | 35.916 |
| Local broker service activated | 36.242 |
| Server broker service activated | 36.244 |
| Processing service activated | 36.246 |
| Processing subscribed and reported started | 37.918 |

Boot ID: `cdfd40393e814917b5edb757677b8672`.
**Initial unattended startup: FAIL (services started after login).**

After= correctly orders process activation. Type=simple does not wait for MQTT
listener readiness; existing connection retries handle that interval. Journals
show both listeners ready and processing authenticated/subscribed successfully.
No startup errors were found in the initial invocation through five seconds after
application readiness, and no services had restarted.

The verifier compares boot-monotonic service activation and processing readiness
with the earliest shazy user-class login in systemd-logind's current-boot journal.
Greeter and user-manager sessions are excluded. It requires Linger=yes, readable
journals, readiness before login, unchanged active services and NRestarts=0.
Missing timing evidence is never treated as an unattended PASS. Wait at the VM
login screen for 90 seconds after boot to make this distinction observable.

## 3. Changes made and approval state

Added `scripts/reboot-test.py` and this report. No application, schema, ACL, TLS,
Python, network or service unit files have been changed. New test evidence and
SQLite backups are confined to ignored `.local/reports/reboot-test/` (0700).

The user confirmed VMware snapshot **SimuGW_PreReboot** and VMware console access.
This is user-confirmed recovery availability, not a guest-verified snapshot.
The older backup path cited in REFACTOR.md is absent; it is not the recovery path
for this test.

The user explicitly approved `sudo loginctl enable-linger shazy`. This changes
the per-user linger flag `/var/lib/systemd/linger/shazy`; logind can then launch
the existing user manager at boot and retain it after logout. Other already-enabled
user units may also start earlier. No unrelated unit configurations will be edited.
Rollback, if needed and authorized: `sudo loginctl disable-linger shazy`.

The attempt `sudo -n loginctl enable-linger shazy` was denied with
`sudo: interactive authentication is required`. The user then applied the approved
command interactively and confirmed the result. Independently verified
**Linger=yes** and root-owned `/var/lib/systemd/linger/shazy` (0644).
All three services remain enabled and active. The user explicitly approved reboot
with “Approve reboot now”. Final preparation passed immediately before the reboot
request. The subsequent reboot and successful post verification are recorded below.
This finalization runs the existing regression workflow and updates this report;
it makes no application, dependency, security policy, network or unit changes.

## 4. Reboot preparation and independent resume procedure

Run commands from the project directory. Observation modes do not start/restart
services, change startup configuration or reboot. The verifier takes the existing
test lock to prevent overlap with the suite. Avoid other publishers throughout.

After the approved linger change has been applied, verify it:

```bash
cd /home/shazy/DATN_VMware/SimuGW
loginctl show-user shazy -p Linger
.venv/bin/python scripts/reboot-test.py prepare
```

Prepare must finish with `functional_pass: true` and `boot_timing.linger: yes`.
The current boot may still show unattended FAIL because it began before linger
was enabled; only a new boot can prove recovery. Prepare sends six fresh messages,
saves their source data/receiver evidence and a consistent SQLite backup using
SQLite's backup API, and writes `.local/reports/reboot-test/prepared.json` with
the boot ID and evidence folder. It never deletes or edits replay rows.
Re-run prepare immediately before the approved reboot if delayed.

Before reboot, confirm snapshot/console availability, review the saved prepare
results, and obtain **separate explicit approval to reboot**. A reboot may terminate
Codex and the terminal. Only after that approval, the operator may run:

```bash
sudo systemctl reboot
```

Leave the VM at its login screen for 90 seconds, without logging in through the
GUI, console or SSH. Then log in, reopen a terminal, and run promptly:

```bash
cd /home/shazy/DATN_VMware/SimuGW
.venv/bin/python scripts/reboot-test.py post
```

Do not manually start/restart services or run the regression suite first: that
would obscure the recovery evidence. The post command requires a different boot
ID. It captures units, service properties, ports, journals, logind sessions, boot
status, versions, certificates and paths before publishing any probes. It compares
all saved replay rows before normal traffic can trigger expiry cleanup, then
tests a saved unexpired ID with a fresh timestamp. The refreshed timestamp isolates
anti-replay from the separate 120-second timestamp-freshness rule.

Complete post verification within eight minutes of prepare. Replay TTL remains
600 seconds; if all saved IDs have expired, replay-across-boot is **NOT RUN**, and
the verifier exits unsuccessfully. Do not extend TTL or manipulate the DB to
obtain a pass. Save evidence, prepare again, and request a repeat reboot if needed.

The post phase requires all checks including unattended startup to pass. A failed
probe exits nonzero and preserves evidence for diagnosis. No automatic repairs or
reboots are performed. A same-boot guard was exercised successfully: it rejected
post verification before any MQTT probes because the boot ID had not changed.

## 5. Post-reboot service status and reboot evidence

**PASS: reboot completed and post-reboot validation succeeded.** Evidence:
`.local/reports/reboot-test/20261110T201717.250716Z-post/`.
The saved `results.json` reports `phase_result: PASS` and all mandatory checks PASS;
the current boot ID was independently checked before regression and matches it.

| Event | Seconds since boot |
|---|---:|
| Local broker service activated | 17.100 |
| Server broker service activated | 17.106 |
| Processing service activated | 17.113 |
| Processing subscribed and reported started | 20.545 |
| First shazy user login | 172.302 |

Boot changed from `cdfd40393e814917b5edb757677b8672` to
`d185d94f2c3845479fe1d002b611bde0`. With **Linger=yes**, all three services
started without a user login; processing was ready approximately 151.758 seconds
before the first login. All three were enabled and active/running with NRestarts=0.
Ordering, authenticated subscription, readable journals and startup logs passed;
`startup-errors.json` is empty. No manual service start was needed for this result.

The initial approved command
`systemctl --no-ask-password reboot` returned exit 1:
`Call to Reboot failed: Operation denied due to active block inhibitor`.
At that attempt the boot ID remained unchanged. GNOME reported
a shutdown inhibitor with reason `A foreground process is running` (flags=1;
application ID empty). No force option, inhibitor override, process termination,
or alternate reboot attempt was used by the verifier. Evidence: `reboot-action.json` and
`reboot-inhibitor.txt` under `.local/reports/reboot-test/`.

The user subsequently completed the reboot and supplied the successful post
evidence above. The earlier inhibitor refusal is historical and no longer blocks
this test. Guest evidence proves the changed boot and recovery; it does not
independently establish which desktop control was used to initiate the restart.

Preparation used for the completed reboot: `.local/reports/reboot-test/20261110T201223.970109Z-prepare/`.
All functional checks PASS; Linger=yes; 6/6 received and confirmed; SQLite backup
saved. `prepared.json` points to this fresh state. The earlier approved reboot
request used `20261110T201039.975156Z-prepare/`; its refusal is preserved separately.

Inspection/baseline evidence:

- `.local/reports/reboot-test/20261110T193807.841618Z-baseline/`: successful baseline.
- `.local/reports/reboot-test/20261110T193837.018438Z-prepare/`: preparation rehearsal;
  linger was still disabled. Refresh before reboot.
- `.local/reports/reboot-test/20261110T194317.543314Z-prepare/`: final preparation
  after enabling linger; functional checks PASS, Linger=yes, 6/6 delivered and
  confirmed, SQLite rows and consistent backup saved. This was superseded by
  the final refresh after explicit reboot approval.
- `.local/reports/reboot-test/20261110T193922.592449Z-post/`: intentional same-boot
  refusal, **not** a post-reboot test result.

Each observation folder contains results.json, unit/status/property snapshots,
boot-monotonic service and logind journals, startup-error candidates, listener
inventory, certificate checks, runtime-path permissions, and MQTT/SQLite evidence
when probes ran. Probe-induced authentication failures and ACL denials are expected
security evidence; they are kept separately from the startup error scan.

## 6. MQTT forwarding results

Successful baseline: **6/6 source messages received and 6/6 forwarding confirmations**,
three per node. The verifier uses the existing mock payload generator and MQTT
Connection class for publishers and the authenticated TLS receiver. It checks
source fields, message identities, gateway metadata, QoS 1 and retain=false.
No extra or duplicate forwarded messages were received in this run.

TLS 1.3 was negotiated with CERT_REQUIRED and hostname verification enabled.
Anonymous login and wrong passwords were rejected. A node_01 publish to node_02's
topic produced a new broker `Denied PUBLISH` log and no receiver delivery. An
out-of-range payload produced SCHEMA_INVALID; a repeated accepted ID produced
REPLAY_DETECTED. SQLite integrity was ok and a consistent backup was saved.
All three services remained active with no restarts.

The successful post phase independently repeated **6/6 received and confirmed**,
with no extra deliveries. Verified TLS 1.3, anonymous/wrong-password rejection,
broker ACL denial with no delivery, schema rejection and live replay rejection
all passed again. See post `results.json`, `sent.json`, `received.json`,
`gateway-events.json` and `mqtt.log`.

**SQLite persistence across reboot PASS:** all saved replay rows were preserved
before probes. An unexpired pre-reboot ID, resent with a fresh timestamp, produced
`REPLAY_DETECTED` and was not forwarded. See `replay-before-probes.json` and
`persisted-replay-probe.json`; SQLite integrity and backup checks also passed.
QoS 1 permits duplicates in failure scenarios; this test makes no exactly-once
or durable-outbox claim.

## 7. Regression test results

Before broker probes: **26/26 unit tests PASS**, 0.49 seconds. Evidence:
`.local/reports/reboot-test/unit-tests.xml` and `unit-tests.log`.

Final unit precheck: **26/26 PASS**, 0.45 seconds, before the full regression.
Evidence: `.local/reports/reboot-test/final-unit-tests.xml` (also copied into the
regression folder below).

Full post-reboot regression: **50/50 PASS**, 50.25 seconds; runner and wrapper
exit codes **0**. **0 FAIL, 0 errors, 0 SKIP, 0 NOT RUN** among the 50 cases.
This is a fresh run on the verified post-reboot boot ID, not a historical result.
Executed command:

```bash
.venv/bin/python scripts/reboot-test.py regression
```

This executes the required `bash scripts/test.sh`, preserves its log, JUnit,
test-results report and pip check in a timestamped reboot-test folder, and requires
exactly 50 cases with no failures/errors/skips and a successful runner exit code.
It refuses to run before a successful post phase on the current boot. The existing
test runner restores the gateway/server on exit; the wrapper verifies all three
services are active/running afterwards.

Evidence: `.local/reports/reboot-test/20261110T202317.787864Z-regression/`.

| Test group | PASS | FAIL / errors / SKIP |
|---|---:|---:|
| Unit | 26 | 0 / 0 / 0 |
| Broker-backed integration/security/recovery | 21 | 0 / 0 / 0 |
| Stress (2, 5, 30 messages/s/device) | 3 | 0 / 0 / 0 |
| Total | 50 | 0 / 0 / 0 |

All **AT-01 through AT-25 PASS** in `acceptance-results.json` and
`test-results.md`. `pip-check.txt`: **No broken requirements found**.
`all-tests.xml`, `all-tests.log`, `regression.log`, `services.log`, per-test
`evidence/`, `seed-run.json`, `performance.md` and stress JSON/CSV files are
preserved in the regression folder. The raw generated `test-results.md` contains
an older AT-22 boilerplate paragraph saying reboot testing was not run; that
paragraph describes the suite's own process-restart scope and predates this
separate reboot exercise. Section 5 and the successful post evidence supersede
that paragraph for actual boot recovery, snapshot approval and linger state.

Stress sent 60 messages at each per-device rate. At 2 and 5 messages/s/device,
60/60 were accepted and confirmed with no rejections. At 30 messages/s/device,
28 were accepted and confirmed and 32 rejected by rate limiting; no forward
failures occurred. CPU, RSS, throughput and latency measurements and their
methodology are retained in `performance.md`; these are VM functional benchmarks.

Independent verification after the wrapper completed:

| Service | Enabled | Active / substate | NRestarts | ExecMainStatus |
|---|---|---|---:|---:|
| simugw-local | yes | active / running | 0 | 0 |
| simugw-server | yes | active / running | 0 | 0 |
| simugw-processing | yes | active / running | 0 | 0 |

See `service-final.json` for the wrapper check and
`services-after-regression.txt` for the subsequent independent check.
`processing-after-regression.log` confirms successful verified server and local
MQTT connections and the application `started` event at 20:24:10 UTC.
Both listeners remain on loopback ports 1883 and 8883 and Linger=yes; snapshots
are in `ports-after-regression.txt` and `linger-after-regression.txt`.
The suite deliberately stopped/restarted processing and the mock server for its
tests. NRestarts=0 counts automatic failure restarts, not these intentional stops.

## 8. Problems encountered and fixes

- Approved reboot was rejected by GNOME's active shutdown inhibitor, reason
  `A foreground process is running`. Inspection identified the session inhibitor;
  no automatic override was attempted. Normal desktop Restart confirmation
  required user interaction. The subsequent reboot and post validation passed;
  the original refusal remains preserved as evidence.

- Unattended startup was not configured initially (Linger=no). After approval,
  interactive sudo authentication was required. The user applied the change;
  Linger=yes was independently verified. The subsequent post test proved service
  readiness before login and resolved this initial startup failure.
- Host snapshot state cannot be queried from this guest. The user confirmed the
  named snapshot and console recovery path. The documented older backup is absent.
- Initial verifier baseline recorded a validation assertion FAIL despite the
  gateway correctly rejecting the bad schema. The gateway extracts message_id only
  after successful schema validation. The verifier now correlates this rejection
  by its new event position, device and exact SCHEMA_INVALID reason; the failing
  run is preserved in `20261110T193725.834125Z-baseline/`. The succeeding baseline
  retained all six-delivery, rejection, ACL, authentication and replay assertions.
  Application code and existing tests were unchanged.

## 9. Final assessment

| Acceptance criterion | Current result |
|---|---|
| 3/3 services start at boot without login | PASS after approved linger change and reboot |
| 3/3 services remain active | PASS after post probes and full regression; also enabled |
| Service ordering and authenticated subscription | PASS |
| MQTT authentication and ACL | PASS post reboot and regression |
| Verified MQTT TLS | PASS; post probe negotiated TLS 1.3 |
| 6/6 forwarding | PASS post reboot, no extra deliveries |
| SQLite persistence across reboot | PASS; saved unexpired ID rejected as replay |
| Full regression 50/50 | PASS; all 25 SRS acceptance IDs PASS |
| No unexpected startup errors | PASS; empty post startup-error scan |

**Overall: PASS.** Reboot recovery and the requested complete regression are
finished with no outstanding blocker or required VM test left failing or unrun.
Only this report and generated ignored `.local/` evidence/runtime artifacts were
changed during final regression and documentation; no unrelated changes were made.

Remaining limitations:

- This validates the Ubuntu VMware testbed. Raspberry Pi Zero 2W / Debian 13
  hardware deployment and performance remain untested here. Radio networking,
  physical ESP32 firmware and a real backend are outside this processing testbed.
- MQTT QoS 1 can duplicate deliveries. There is no durable outbox or exactly-once
  end-to-end guarantee; outages and abrupt power loss can lose messages. The
  regression checks failure accounting and recovery, not durable delivery.
- Replay protection has a 600-second window; real nodes require synchronized
  clocks for the 120-second past / 30-second future timestamp policy.
- Certificates and credentials are local mock test material. Real deployment
  requires appropriate server trust, protected credentials and certificate renewal.
- VMware snapshot/console recovery availability was user-confirmed; the guest
  cannot independently verify the host snapshot. This did not block the completed
  approved reboot and recorded recovery checks.
