# M04 software release qualification

**Cloud-verified software release candidate. Physical deployment pending.**

Qualification is conditional on the final release workflows being green; the
live CI result and exact head are recorded in M04_CLOUD_RUN.md and PR11.
This does not complete04.8 or05.0. No auto-merge or hardware deployment is enabled.

## Milestone inventory and evidence

| Milestone | Code checkpoint | Software evidence |
| --- | --- | --- |
| 04.3 | cbff84c +813f83c; qualification22cc60c | USB/OTA CI PASS,1084115/1966080 application bytes;42 host scenarios PASS |
| 04.4 | 1a54c88 |185 unit /220 full isolated Gateway PASS;2 installed-systemd deselected |
| 04.5 | 164a4e3 | new-directory/no-overwrite preparation,14 public templates, read-only inspection and15 repository checks PASS |
| 04.6 | 2ca88f2583cb3df922f8be28ebc32089eae41282 |161 Server cases PASS, including30 live integration; full source-to-Grafana pipeline, typed storage, restart/outbox/inbox and dashboard selection |
| 04.7 | final CI/checkpoint recorded in campaign log |18 repository checks, fast feedback gate, full security/history scan and final CI required |

Baseline is64d6bca8f88b685b5256f27d9aea16f3558fbb8a; prerequisite PR10 is merged
and its expected headad8ef660c4dafd5c3bca5ffcf06c4958aba85aad is verified ancestry.
The pre-existing audit is absent from the fresh Cloud checkout; no existing audit
file was changed/deleted, and its historical hash is not presented as reverified.

Changed-file inventory is exact and reproducible:

```sh
git diff --name-status 64d6bca8f88b685b5256f27d9aea16f3558fbb8a HEAD
```

## Fast feedback and release gate

Use separate pinned environments, not mixed conflicting pytest/Paho locks:

```sh
python3.13 -m venv Gateway/.venv
Gateway/.venv/bin/python -m pip install -r Gateway/requirements.lock
python3.13 -m venv Server/.venv
Server/.venv/bin/python -m pip install -r Server/requirements-dev.txt
python3.13 -m venv .venv
.venv/bin/python -m pip install -r Node/requirements-build.txt
python3.13 tools/verify_release.py
python3.13 tools/verify_release.py --full
```

The full local gate needs native Mosquitto/password tools, Docker/Compose,
OpenSSL, g++ and PlatformIO package access. It builds a new tracked-source-only
Node sandbox with the empty example header; it never reads/overwrites private
Node Wi-Fi/OTA/MQTT configuration. `--build-ca PATH` supplies an optional trusted
build CA to the disposable Server build; TLS verification is never disabled.

Local PlatformIO registry access is denied by Cloud policy. Firmware compilation
was therefore actually executed in GitHub's Node CI; it is NOT claimed locally.
All available other release checks ran locally. GitHub CI independently repeats
firmware, Gateway, Server/pipeline, security, generators and links for the final
commit. Native installed-systemd and physical radio/UTC tests remain pending.

## CI policy and measured baseline

All four workflows retain their named checks and security coverage. Independent
workflows run concurrently. Existing Python caches remain, with Gateway lock
included in Server pip caching and pinned PlatformIO pip caching added. A new
PlatformIO cache stores only public SDK/toolchain/platform/library dependencies;
never private headers, credential-bearing firmware objects or Node/.pio/build.
USB/OTA outputs are built freshly, hashed and uploaded with resolved package data.
Security scans the complete reachable history with pinned/redacted Gitleaks8.30.1,
including its synthetic-detection regression. Obsolete security runs now cancel
within their own ref, while the replacement still scans the complete history.

Branch-protection GET returned403 (integration lacks administration); ruleset
inspection also returned403 (repository plan). Consequently no new path-based
skipping is introduced. The existing Node trigger path filter is removed so its
named check is always reported for main PRs; no required-check policy is guessed
or altered. Reducing unrelated full-stack work is deferred until that policy can
be inspected safely. Cheap unit checks remain at fast and packaging gates.

Observed cold dependency/build baseline for identical firmware source813f83c:
USB167.04s, OTA69.13s on Ubuntu24.04 GitHub runner, platform8.0.0, Arduino3.3.12,
RISC-V toolchain14.2.0+20260121. Later cache observations belong in the campaign
log with the actual run/commit. No speedup is claimed without comparable data;
runner/network variation and fresh build work remain. Gateway baseline212 cases
81.60s versus extended220 cases88.28s is different work, not a speedup comparison.

## Hardware prerequisites and acceptance

- Review the prepared package in deploy/m04/README.md, matching shunt/calibration,
  regulatory country, same-radio AP/STA channel, DHCP subnet and reachability.
- Preserve all credentials, interfaces, state databases, broker persistence and
  volumes. Supply a synchronized Pi-local NTP source; no public Node Internet
  assumption. Validate cold-boot no-time suppression and later recovery.
- Deploy Server support first, preserving VMware8884→TLS8883 mapping and verified
  CA/SAN/hostname. Then Gateway schema/runtime together; only then hand node_01
  from mocks to real hardware. Never mix indistinguishable mock/physical identity.
- Verify local QoS1/PUBACK, source omission/age, UI raw/calibrated values, peripheral
  rail meaning, actual typed storage, duplicate handling and original event time.
- Perform approved upstream outage, restart/power-loss and reboot-persistence
  acceptance with state backups. A local broker PUBACK is not durable Gateway
  acceptance or Influx storage; no exactly-once claim is made.
- Establish USB/OTA recovery before uploading private firmware. Test physical
  sensor scheduling, acquisition, INA219/shunt and clock accuracy on the board.

Rollback: stop new producers first, preserve/drain queued Extended data, keep
Server support until Gateway can no longer emit unsupported fields, then restore
reviewed code/config only. Never delete queues/volumes/history, reset a database,
regenerate installed secrets or silently change types to perform rollback.

## Environment and unavailable verification

Local: Debian13 managed Cloud, Python3.13.5, x86-64,3 visible CPUs, Docker29.9.2;
Gateway native Mosquitto2.0.21; isolated Node/Server brokers2.0.22, Influx2.7.12,
Grafana11.6.12. Native tools were extracted into ignored task-owned directories
from signed Debian metadata, without installing services. Browser smoke logged
in and rendered the new dashboard with18 visible query requests /0 errors; API
coverage executes every panel for both devices.

No physical Raspberry Pi/ESP32/installed Ubuntu/VMware network, deployed private
credential, production sensor data or live history was modified. Generated test
volumes are retained, including restore-test volumes. Native/physical deployment,
privileged nftables validation and actual Wi-Fi/time/OTA acquisition acceptance
are explicitly not Cloud-tested.
