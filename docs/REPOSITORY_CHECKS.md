# Reproducible repository checks

The [Milestone 04.1 MQTT contract](contracts/m04/README.md) has an offline
registry/fixture check: `python3 -B tools/check_m04_contract.py`. Its regressions
run in the existing tools unittest discovery below; no live services are used.
After backend implementation, use
`Gateway/.venv/bin/python -B tools/check_m04_contract.py --target` for real
validators in memory, and `python3 -B tools/generate_m04_runtime.py --check`
for registry/schema/profile drift. `--current` retains its historical 04.1
baseline purpose and is expected to fail against extended backends; use it on
the pinned baseline checkout. Fixture `current_*` expectations remain unchanged.

Run from `/home/shazy/DATN` or the root of another clone. These checks do not
require live credentials, use production brokers, or operate Docker volumes.

```sh
python3 tools/check_links.py
python3 -m unittest discover -s tools -p 'test_*.py'
python3 tools/security.py --self-test
# After deliberately staging reviewed paths, scan the actual index changes:
python3 tools/security.py --staged
```

The Markdown checker resolves relative file/image/reference-definition links
against each document's actual location and the Git tracked/new-unignored file
inventory. Ignored runtime files cannot make a clone-only link pass. It follows
no external URLs and does not validate heading fragments. Historical ignored
artifact references are code, not links. Missing paths or paths escaping the
repository fail the check. Link and path-policy regression tests are offline.

The security command rejects tracked runtime, environment, database, key, backup,
log and toolchain paths. Reviewed `.env.example` and `.env.cohosted.example` are
public non-secret settings. Content scanning uses **Gitleaks 8.30.1**, downloaded
from its official versioned release with fixed SHA-256 checksums in
`tools/security.py` (Linux x64/arm64). No broad allowlist is used. A preinstalled
`GITLEAKS_BIN` may be selected, but its exact version is checked.

By default all reachable Git history is scanned. CI checks out full history,
including the PR merge/head, with read-only contents permission. A positive
regression constructs a nonfunctional synthetic token-shaped canary in memory;
it must be detected, and safe content must pass. No real application credential
is required. Scanner output is fully redacted and suppressed; only status and
forbidden filenames are printed. A detected secret or scanner/download error
fails the workflow. Never print a discovered value when investigating a failure.

## Gateway

From `Gateway/`, use the existing Python 3.13.5 venv or create a new isolated one
and install `requirements.lock`. OpenSSL, Mosquitto and mosquitto_passwd are
required; GitHub's Ubuntu 24.04 job installs distro packages. Local VM fallback
uses the existing `.tools` binaries without copying live runtime material.

```sh
.venv/bin/python scripts/ci-test.py --unit-only
.venv/bin/python scripts/ci-test.py --reports .local/reports/isolated
```

The runner copies only src/scripts/tests/config plus public Python configuration,
provisions a new protected runtime under a temporary directory, chooses two free
loopback ports, and executes pytest with `-m 'not systemd'`. Real broker processes
are owned and terminated by fixtures, including outage/reconnect tests. The
private test directory is removed. Only JUnit and bounded stress JSON/CSV are
exported; credentials, keys, environment files and private broker logs are never
uploaded. A failing pytest command returns nonzero and fails CI.

The original suite's 85 unit, 25 portable broker integration and 3 stress cases
run, plus the new provisioning regressions. The two original installed-systemd
checks remain opt-in, meaningful operational tests and are explicitly deselected.
They cannot run in the disposable CI sandbox. Do not pass `--run-systemd` casually:
those checks control installed services and require a separately scheduled VM
verification/recovery plan. Physical boot, Wi-Fi and SD-card power loss remain
Milestone 04 work.

## Server

From `Server/`, install `requirements-dev.txt` into a separate Python 3.13 venv:

```sh
python -m ruff check server scripts tests
python -m pytest -q -m 'not integration'
docker compose config --quiet
```

Keep live tests off the VMware production project. The existing GitHub-hosted
Server CI continues its full synthetic Docker integration/backup/restore/load
verification in unique disposable projects. Repository Security and Gateway CI
are separate PR/main/manual workflows; none uses the real VM's secrets or state.
