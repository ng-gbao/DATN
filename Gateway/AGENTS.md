# AGENTS.md — Instructions for Codex

You are implementing an **IoT Gateway Processing testbed** on an existing **Ubuntu 26.04.1 LTS VMware guest**. The real deployment target is **Raspberry Pi Zero 2W, Debian 13, Python 3.13.5**.

Read **docs/SRS.md**, including its original execution-task annex, completely before modifying the system. Treat SRS acceptance tests as the source of truth. Do not silently narrow the scope.

## Mission

Implement, run, debug, test, and document the complete Gateway **data-processing** pipeline, using mocked ESP32 publishers and a mock MQTT receiving broker. Do not implement Wi-Fi AP/STA, hostapd, dnsmasq, NAT, actual ESP32 firmware, backend, database, or dashboard.

## Scope of autonomy

- You may inspect, create, and edit files **in this project**, install necessary dependencies **inside this disposable VM** when authorized, create local broker test instances and services, run tests, and repair defects.
- Never make changes to the VMware host, physical Raspberry Pi, LAN router, other physical networks, or external servers.
- Do not overwrite existing system services or network configuration. Inspect active ports and running Mosquitto instances before provisioning. Prefer project-specific configurations, service unit names, and data directories.
- Before privileged changes, check VM snapshot/rollback availability and list exactly what will change. Do not reboot automatically if it might disconnect the user without an agreed rollback path.
- Preserve the system Python 3.14.4; use isolated **Python 3.13 `venv`**. If absent, install Python 3.13 alongside the system interpreter using a verified supported approach. Do **not** change `/usr/bin/python3` or system-wide alternatives.
- Never commit passwords, private TLS keys, live credentials, state databases, or plaintext `.env` files. Generate mock test credentials locally. Do not disable TLS certificate or hostname verification to make a failing test pass.
- When access is denied or additional approval is required, request it; do not invent bypasses.

## Implementation conventions

- Main application: Python 3.13, Paho MQTT 2.x, jsonschema, Python stdlib (`tomllib`, `logging`, `sqlite3`, `time`, `datetime`), minimal dependencies.
- MQTT 3.1.1, QoS 1 telemetry, no retained telemetry.
- Local broker uses authentic credentials and ACL; gateway application must not assume publisher username is present in received MQTT message.
- Mock server broker uses TLS with validation; separate instance from local broker.
- Store config as TOML (non-secrets) and credentials in environment variables or protected EnvironmentFile.
- Keep application code in `src/`, grouped tests in `tests/`, operational/mock tools in `scripts/`, and configuration/schema/ACL/Pi unit in `config/`. Authored documentation belongs in `docs/`. Generated runtime, logs, state, caches, user-unit copies and test evidence belong in ignored `.local/`. Keep `.venv/` and `.tools/` in place.
- Use clear per-message reason codes, correct counters, structured logs and a replay cache backed by SQLite.
- Do not claim exactly-once delivery. Keep Server outage behavior explicit and test it.
- Treat provided JSON schema and reference config as normative initial contracts, but update them together with SRS if a verified incompatibility requires a change; clearly document every change.

## Testing and debugging workflow

1. Inventory OS, `python3`, `python3.13`, current `systemctl` services, network-bound ports and package versions.
2. Plan modifications that do not disrupt unrelated VM services.
3. Implement **one vertical slice at a time** with automated tests.
4. Run unit tests first, then broker-backed integration/ACL/TLS tests, then stress tests.
5. For a failure: collect log/trace and reproduce, identify root cause, fix code/config, rerun the failing test, then regression tests.
6. Do not delete failing tests, weaken security, ignore exceptions, or edit expected results to force PASS.
7. If an issue cannot be resolved after **three meaningful diagnostic/fix attempts**, record a BLOCKER with evidence and continue independent tasks; do not spin endlessly.
8. Preserve tests, run commands, logs, reports and exact outcomes; distinguish PASS, FAIL, SKIP and NOT RUN.

## Deliverables

- Fully operational Gateway processing software and integration testbed.
- Reproducible install/run/test/report scripts.
- Mosquitto broker ACL/password setup and mock server TLS configuration.
- Unit/integration/security/stress tests mapped to SRS IDs.
- systemd unit and a Raspberry Pi deployment guide.
- `.local/reports/test-results.md` and `docs/IMPLEMENTATION_REPORT.md` and `docs/REFACTOR.md` with evidence and outstanding issues.

**Definition of Done:** all MVP acceptance tests pass in the VM or a genuine, documented external blocker prevents completion. Never state success without executed tests and their results.
