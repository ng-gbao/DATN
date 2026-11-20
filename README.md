# DATN: IoT Node - IoT Gateway - Server

One repository contains three independently deployed components:

```text
Node/ (future ESP32 firmware; Python mocks available today)
  → Gateway/ local authenticated MQTT → validation and replay protection
  → SQLite durable outbox → verified MQTT TLS
  → Server/ Mosquitto → durable consumer → InfluxDB → Grafana
```

| Directory | Purpose | Deployment |
| --- | --- | --- |
| [Gateway](Gateway/README.md) | Processing, security checks, durable forwarding, mock nodes and tests | Python 3.13, Mosquitto, three systemd user services on this VM; Raspberry Pi target |
| [Server](Server/README.md) | MQTT TLS, consumer, telemetry storage and dashboards | Docker Compose project `datn-server` |
| [Node](Node/README.md) | Future ESP32 firmware | Placeholder |
| [docs](docs/) | Cross-component reports | [Migration](docs/MONOREPO_MIGRATION.md), [original integration](docs/INTEGRATION_REPORT.md) |

The private repository is `ng-gbao/DATN`; PR #5 completed the monorepo migration.
Clone with `git clone https://github.com/ng-gbao/DATN.git`.
See [deployment modes](docs/DEPLOYMENT_MODES.md) for fresh co-hosted versus Pi-to-VM
configuration and [historical reports](docs/HISTORY.md) for execution-time paths.

## Gateway deployment

Run Gateway commands from `Gateway/`. The existing VM installation is
`/home/shazy/DATN/Gateway`; retain its `.venv/`, `.tools/`, `.local/runtime/`,
and `.local/state/replay.sqlite3` including any WAL/SHM files. Credentials and
runtime files are intentionally untracked. Never reprovision an existing runtime.

```sh
cd /home/shazy/DATN/Gateway
.venv/bin/python -m pip check
systemctl --user daemon-reload
systemctl --user start simugw-local simugw-server simugw-processing
systemctl --user is-active simugw-local simugw-server simugw-processing
```

The installed processing drop-in selects `config/datn-server.toml` and the
protected `.local/runtime/datn-server.env`. It forwards to the Server at
`127.0.0.1:8884`, validating the existing CA. The mock TLS broker remains on
8883 and Local MQTT on 1883. Logs are under `.local/logs/`; replay and outbox
share the existing SQLite database. See [VM setup](Gateway/README.md) for a
fresh environment and [Pi deployment](Gateway/docs/DEPLOY_PI.md) for hardware.

The service installer creates base units only; for an existing deployment,
preserve the integration drop-in and use the migration report's path procedure.
To install a fresh integration profile, securely supply the matching Server CA
and Gateway account first, then create a user-unit drop-in with:

```ini
[Service]
EnvironmentFile=/home/shazy/DATN/Gateway/.local/runtime/datn-server.env
ExecStart=
ExecStart=/home/shazy/DATN/Gateway/scripts/run.sh --config config/datn-server.toml
```

## Server deployment

Run Compose from `Server/`. `compose.yaml` fixes the default project name to
`datn-server` regardless of the checkout directory. Keep the existing `.env`,
`secrets/` and all volumes. This VM exposes MQTT TLS on loopback port 8884 and
Grafana on loopback port 3000; InfluxDB has no published host port.

```sh
cd /home/shazy/DATN/Server
docker compose config --quiet
docker compose up -d --no-build --wait --wait-timeout 180
docker compose ps -a
```

Build an updated Server image deliberately before deploying source changes.
For first-time provisioning only, follow [Server deployment](Server/docs/DEPLOYMENT.md).
Do not regenerate secrets, reset databases, or delete volumes on upgrades.
After moving a checkout, back up and recreate affected containers so their bind
mounts follow the new directory; a container restart alone retains old mounts.

## Verification

```sh
cd /home/shazy/DATN/Gateway
.venv/bin/python scripts/ci-test.py --unit-only
cd /home/shazy/DATN/Server
python3.13 -m pytest -q -m 'not integration'
```

Use a separate Python 3.13 test environment for Server development dependencies.
Gateway CI runs unit, isolated real-broker TLS/ACL/replay/outbox and bounded stress
tests in a temporary source copy. Two installed-systemd checks remain explicit
operational tests. No runner uses the VM's services, credentials or state.
[Offline repository checks](docs/REPOSITORY_CHECKS.md) cover links and content secrets.

Server CI runs from `Server/`; its live suite creates a unique disposable Docker
project with synthetic credentials and ports on a GitHub-hosted runner. It never
uses this VMware deployment. Gateway unit tests use temporary SQLite state;
broker/service tests and the bounded milestone scripts are local operational
tests and must be scheduled deliberately. The latter add synthetic telemetry and
verify actual Influx persistence and Grafana queries. See the migration report
for executed results and backup/rollback details.

## M04 cloud release candidate

The [campaign checkpoint](docs/progress/M04_CLOUD_RUN.md) records sequential
04.3–04.7 verification. [Integration evidence](docs/progress/M04_INTEGRATION.md)
uses isolated resources only. [Deployment preparation](deploy/m04/README.md)
never installs services or changes hardware networking. Firmware
[MQTT behavior](Node/MQTT.md) preserves OTA/HTTP/sensor/OLED operation.

Fast feedback: `python3 tools/verify_release.py`. Complete local gate (requires
PlatformIO registry access): `python3 tools/verify_release.py --full`.
Cloud firmware builds and all release workflows must pass before qualification.
**Cloud-verified software release candidate. Physical deployment pending.**
This does not complete Milestone04.8 or05.0.
