# SimuGW — IoT Gateway Processing Testbed

Python 3.13 gateway with two authenticated IoT nodes, a local Mosquitto broker and
a separate TLS mock server. Gateway behavior, ACLs, schema and MQTT contracts are
specified in [docs/SRS.md](docs/SRS.md). No radio, firmware or backend is included.

```text
src/gateway/       Gateway application
config/            TOML, telemetry schema, broker ACLs and Pi service template
scripts/           Bootstrap, service management, reporting and mock clients
tests/             Unit, integration, stress tests and example fixtures
docs/              Specification, implementation, deployment and refactor reports
.local/            Generated runtime, logs, state, caches, units and test evidence
.venv/             Existing Python 3.13.5 environment (kept in place)
.tools/            Existing project-local tools and broker libraries (kept in place)
```

Run commands from `Gateway/` (the component root):

```bash
export PYTHONPYCACHEPREFIX="$PWD/.local/cache/python"
bash scripts/bootstrap.sh
.venv/bin/python scripts/install-user-services.py
systemctl --user enable --now simugw-processing
bash scripts/test.sh
```

Bootstrap uses a SHA256-checked PyPI uv wheel and isolated CPython 3.13.5. On this
Ubuntu VM it extracts distro Mosquitto packages into .tools without installing
system packages or changing system Python. Existing credentials and certificates
are retained. The user-unit installer writes generated copies to .local/systemd/
and installs only the project's units in the user's systemd directory.

The default test runner now creates an isolated temporary source copy, fresh
synthetic credentials/TLS certificates, two loopback brokers on free ports, and
separate SQLite/log state. It never controls installed services or reads live
runtime credentials. Unit, real MQTT security/recovery and all three bounded
60-message stress cases run locally and in GitHub Actions. Safe JUnit and stress
reports are written to `.local/reports/isolated/`; private runtime material stays
in the disposable directory and is removed afterward.

```bash
.venv/bin/python scripts/ci-test.py --unit-only
.venv/bin/python scripts/ci-test.py --reports .local/reports/isolated
```

Two tests marked `systemd` remain manual operational checks and are deselected
from isolated runs. Only use `--run-systemd -m systemd` in a deliberately scheduled
VM verification with publishers paused and an operator-managed service recovery
plan; those tests restart/stop installed processing and must not run in CI.
See [repository checks](../docs/REPOSITORY_CHECKS.md). Historical test evidence
remains under ignored `.local/`; historical commands are not the default runner.

For standalone mocks, use separate terminals with the cache export above:

```bash
PYTHONPATH=src .venv/bin/python -m scripts.receiver
PYTHONPATH=src .venv/bin/python -m scripts.node --device node_01 --seed 42 --count 10 --rate 1
```

Use a different seed for a fresh run inside the replay window.

```bash
systemctl --user status simugw-local simugw-server simugw-processing
journalctl --user -u simugw-processing -f
cat .local/logs/gateway.summary.json
systemctl --user restart simugw-processing
.venv/bin/python scripts/report.py
# Stop only project services:
systemctl --user disable --now simugw-processing simugw-local simugw-server
```

Secrets, test private keys, password hashes and generated broker configurations live
under .local/runtime/ (0700 directory, 0600 files). Replay state is in .local/state/.
Never commit or deploy .local/; it is ignored as a whole. Public policy lives in
config/local.acl and config/server.acl. Test certificates are for this testbed only;
certificate and hostname verification remain enabled.

See [implementation details](docs/IMPLEMENTATION.md), [Pi deployment](docs/DEPLOY_PI.md),
[original implementation report](docs/IMPLEMENTATION_REPORT.md) and
[refactor report and rollback procedure](docs/REFACTOR.md).

Milestone 02 connects the existing processing service to the sibling `Server/`
TLS broker on port 8884 using `config/datn-server.toml` and a user-service drop-in.
The original port-8883 mock broker and configuration remain available. See the
[integration report](docs/INTEGRATION_REPORT.md) for setup details, measured results,
protected local credential paths and exact rollback commands.

With that profile installed and both stacks healthy, rerun the bounded live check:

```bash
PYTHONPATH=src PYTHONPYCACHEPREFIX="$PWD/.local/cache/python" \
  .venv/bin/python scripts/verify-datn-integration.py
```

This adds fresh test telemetry and restarts processing and the DATN MQTT broker
to check recovery. Run with other publishers paused. It preserves stored data and
writes evidence under `.local/reports/milestone02-<UTC>/`.


Milestone 03 adds a SQLite durable forwarding outbox in the existing replay
file. Replay claim and exact six-field payload acceptance commit together;
accepted rows survive outages and process termination and retry automatically.
PUBACK clears a row, while DATN-Server deduplicates downstream. This is durable
local acceptance and at-least-once forwarding, subject to documented storage and
ingress limits; it is not exactly-once or a Node acceptance receipt.

See the complete [durable outbox report](docs/DURABLE_OUTBOX_REPORT.md) and
[configuration and acknowledgment boundaries](docs/OUTBOX_CONFIGURATION.md).
The active `config/datn-server.toml` and original `config/vm.toml` both inherit
the bounded `[outbox]` defaults. Do not copy/reset the replay DB on upgrade.

```bash
# Full regression, broker security and bounded VM stress tests:
scripts/test.sh
# DATN live outage/restart/SIGKILL/capacity verification (adds fresh telemetry):
PYTHONPATH=src PYTHONPYCACHEPREFIX="$PWD/.local/cache/python" \
  .venv/bin/python scripts/verify-durable-outbox.py
```

For a fresh real-Server setup, follow [deployment modes](../docs/DEPLOYMENT_MODES.md).

Run live verification with other publishers paused. It makes a verified SQLite
backup, temporarily stops processing, uses isolated Gateway state and a private
TCP relay, then restores the installed processing service in `finally`. It leaves
both brokers, credentials, Docker volumes and existing telemetry in place.
Results belong in `.local/reports/milestone03-<UTC>/`. VMware recovery and database
persistence are tested; Pi execution, microSD endurance and physical power loss
still require hardware testing.
