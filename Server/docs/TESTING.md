# Reproducible thesis verification

Install Python 3.13, Docker/Compose, OpenSSL and the pinned development dependencies:

```sh
python3.13 -m venv work/venv
work/venv/bin/pip install -r requirements-dev.txt
work/venv/bin/ruff check server scripts tests
work/venv/bin/python -m pytest -q -m 'not integration'
work/venv/bin/python -m scripts.verify
```

`scripts.verify` copies source without host secrets into `work/datn-verify-*`,
generates fresh credentials/certificates, uses unique project/image names and
available loopback ports, overrides org/bucket names to exercise configuration,
builds/starts the complete stack, runs all tests and the bounded load smoke, then
removes only its disposable project's containers/networks and retains all volumes. Existing deployments
are untouched. On failure it prints bounded diagnostics. `--keep` retains the
test project for diagnosis; the printed directory and project name identify it.
Its ignored `.env` records the selected ports/project/image; use `cd` into that
directory before inspecting it with Compose. Stop its containers with `docker compose down`
from that disposable directory when done; volume deletion requires a separate operator decision.
Behind a trusted development proxy pass `--build-ca /path/to/ca-bundle.pem`;
TLS validation remains enabled. CI runs the same runner on Ubuntu 24.04.

Coverage includes the original 57 cases plus Grafana datasource health,
authentication, secret-safe provisioning, all dashboard queries against actual
InfluxDB, empty windows, scoped service permissions and idempotent setup,
consumer status, capacity/disk safeguards, and a full offline backup/restore.
The restore test starts a separate project with alternate ports and verifies
stored data, duplicate keys and a user-created Grafana dashboard. All data is
synthetic; no production volume is read or stopped by the disposable runner.

For an explicitly disposable already-running stack, the live suite can be run as
`RUN_INTEGRATION=1 work/venv/bin/python -m pytest -q`. It restarts/stops services;
do not aim it at a production deployment. Without that flag integration cases
are explicitly skipped. Use the fresh runner for repeatable evidence.

## Bounded load smoke

```sh
work/venv/bin/python -m scripts.load_smoke --messages 200 --output work/load-result.json
```

Run this only against a development/disposable stack. It sends 200 unique valid
messages alternating both devices, all with one source timestamp, plus 20
case-variant duplicates and 20 invalid-schema messages. It waits for SQLite
delivery marks, verifies actual Influx point count, rejection logs, deduplication
and consumer health. The count is bounded to 2–2000; timeout is 90 seconds. The
reported rate measures confirmed unique storage and includes CLI/poll overhead;
broker PUBACK timing is reported separately. It does not measure Gateway radio,
TLS handshake latency per message, physical sensors or sustained capacity.

The runner saves its measured JSON to `work/load-result.json`; CI publishes that
non-secret JSON as the `synthetic-load-result` artifact. Test results and measured
performance for this implementation are recorded below after live verification.

### Verified local result

The accepted fresh managed-cloud run passed **64 tests in 93.37 seconds**:
50 unit cases and 14 real Docker integration cases. The original 57 cases and
`SERVER_INTERFACE.md` are unchanged. Lint, Compose validation and secret checks
also passed. Chromium successfully logged in and rendered the dashboard with
no datasource query errors; the API integration case executed every panel query.

| Bounded workload result | Measured value |
| --- | --- |
| Unique mock messages / devices | 200 / 2 |
| Case-variant duplicates | 20, no extra stored points |
| Invalid messages / observed rejects | 20 / 20 |
| Actual Influx points / remaining workload backlog | 200 / 0 |
| Publish phase | 0.103 seconds |
| Confirmed storage phase | 0.925 seconds |
| Confirmed unique storage rate | 216.12 messages/second |
| Consumer health after run | healthy |

Environment: x86-64 managed cloud, 3 host-visible CPUs, Docker 29.9.2, consumer
limited to 1 CPU/256 MiB, Influx 2 CPUs/1 GiB, Grafana 1 CPU/512 MiB. Timings include
host CLI and polling overhead; they are one short synthetic burst, not a service
capacity guarantee. CI generates a new measurement for its own runner.

## Interpretation limits

Source timestamp is the point event time. Dashboard trends use window means,
except categorical AQI uses window last. Stats show the latest available field
in the selected window. The Gateway/device table is a last-observed-source view;
source age is not a heartbeat or connectivity test. `processed_at` is Gateway
processing time, not Server commit time. The contract does not supply security
events, RSSI, packet loss or network latency, so no such metrics are invented.

Cloud Docker tests exercise software on a single host. Ubuntu/VMware host setup,
real firewall rules, remote Pi networking, production CA issuance and real sensor
operation require verification on the deployment hardware. No public deployment
or external infrastructure changes are part of this PR.

## M04 complete-pipeline qualification

Use `python -m scripts.verify --m04 --gateway-python ../Gateway/.venv/bin/python`
from Server after installing the separately locked Gateway environment. The
isolated runner copies only public Gateway runtime/configuration, creates new
local broker credentials, runs the actual Gateway process and verifies complete
source-to-Grafana behavior. Both source and restore-test Docker volumes remain.
See [campaign integration evidence](../../docs/progress/M04_INTEGRATION.md).
