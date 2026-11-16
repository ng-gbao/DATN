# Milestone 03.6 — Repository cleanup and CI hardening

Executed 2026-11-17 Asia/Jakarta (2026-11-16 UTC).

## Executive summary and baseline

This maintenance branch addresses all six findings in the independent audit.
Application processing, MQTT contract, replay/outbox implementation and Server
storage architecture are unchanged. Physical Pi deployment is not performed.

- Repository: private `ng-gbao/DATN`, default `main`.
- Verified branch base: `d2a30379387842493f55e20ef2e415c8a88010b5`.
- Branch: `fix/repository-hardening`.
- The existing local main matched freshly fetched origin/main before editing.
- `docs/GITHUB_REPOSITORY_AUDIT.md` is preserved byte-for-byte and remains
  untracked; it is intentionally excluded from staging and this PR.
- Protected source, audit and Gateway SQLite backups plus runtime inventories are
  under the private external evidence directory:
`/home/shazy/.local/state/datn-hardening/20261116T184355Z`.

## Audit findings and implementation

| Finding | Resolution |
| --- | --- |
| F1: no Gateway CI | New Gateway workflow runs real isolated brokers, unit/security/replay/outbox integration and all three bounded stress cases |
| F2: fresh co-hosted MQTT conflict | Explicit Server cohosted env template/CLI selection, safe Gateway credential templates, documented physical and VM modes |
| F3: missing provisioning parent | Parent preparation, private modes, prerequisites, atomic publication and idempotent preservation, with 10 real isolated regressions |
| F4: 17 broken Server interface links | Corrected all source paths; offline inventory-based checker and regressions; ignored historical evidence rendered as code |
| F5: stale repo/workspace references | Current clone/deployment instructions use ng-gbao/DATN and monorepo paths; historical facts remain in documented archived reports |
| F6: filename-only secret gate | Separate read-only monorepo security workflow scans contents/full reachable history using checksum-pinned Gitleaks; positive synthetic detection and path checks |

## Gateway CI and isolation design

`.github/workflows/gateway-ci.yml` supports PRs to main, main pushes and manual
execution. It uses Ubuntu 24.04, contents:read, CPython **3.13.5** matching current
AT25, locked `Gateway/requirements.lock`, and native Mosquitto/OpenSSL tools.
The job runs `python scripts/ci-test.py` from Gateway and fails on nonzero pytest.

The runner copies only public source/config/tests/scripts and Python configuration
to a new private temporary directory. It creates new synthetic credentials and
TLS material, two free loopback ports, private logs and SQLite state. It never
copies live `.local`, `.venv`, `.tools` or credential/state files. The local VM's
bundled executable may be used read-only; CI uses distro tools.

`tests/brokers.py` owns only those child broker processes. Existing ACL, TLS,
packet-limit, restart, replay, offline queue, storage-pressure and rate assertions
remain meaningful. Integration harnesses use selected ports and this session's
broker logs, start/stop their own brokers and launch processors with the current
Python executable. Readiness is observed from current-process summaries.

The original 115 cases remain represented. Two tests explicitly controlling
installed `simugw-processing` systemd units are retained with the `systemd` marker
and opt-in `--run-systemd`, and are deselected in CI. They cannot run inside the
isolated sandbox. They were not run in this task, since doing so would restart
live services. The other 25 broker integration and 3 bounded stress tests execute
against temporary processes. Each stress case sends 60 messages at bounded rates
2/5/30 per second per device; these are software checks, not Pi sizing results.

`Gateway/scripts/test.sh` now invokes the safe isolated runner by default.
The job uploads only JUnit and stress JSON/CSV, even on test failure. Private
runtime configuration, keys, credentials and broker logs are not uploaded.

## MQTT modes and deployment safety

See [deployment modes](DEPLOYMENT_MODES.md) for complete fresh-install procedures.

| Endpoint | Existing co-hosted VM | Planned physical layout |
| --- | --- | --- |
| Local Node broker | 127.0.0.1:1883 | Reviewed Pi-local/node-facing listener |
| Mock TLS broker | 127.0.0.1:8883 | Optional development testbed |
| DATN Server host TLS | 127.0.0.1:8884 | Deliberately bound VM LAN/DNS, selected published port |
| Internal container MQTT | mosquitto:8883 | mosquitto:8883, unchanged |
| Grafana | 127.0.0.1:3000 | Private access/tunnel, not automatically exposed |

`Server/scripts/provision.py --deployment cohosted` selects the non-secret
`.env.cohosted.example` only for a fresh runtime. The existing standalone default
is unchanged and stays loopback 8883. Both examples default to loopback; no LAN
binding, firewall, certificate or active endpoint change was made.

The physical Pi template explicitly states the host-published port; the default
8883 is overridable to an operator-selected 8884 mapping. TLS chain and hostname
verification remain mandatory. The guide covers bridged/NAT reachability, DNS/IP
SANs, clock sync, Docker forwarding firewall rules, public CA transfer and the
separate publish-only account. Empty example passwords intentionally cannot
authenticate. Filled environment files remain protected and ignored.

## Provisioning repair and regressions

`Gateway/scripts/provision.py` now creates missing `.local` parents with mode
0700, rejects symlinked/unprotected runtime directories, and validates config,
OpenSSL and the password tool before generating material. Libraries use the
actual Python multiarch directory rather than a hardcoded x86 fallback.

Fresh credentials, password hashes and CA/server certificates are generated in
an owned private staging directory, files 0600, and published by directory rename
only after success. Failure removes only that new unpublished staging directory.
An existing complete runtime returns without regeneration; incomplete runtime
is preserved and requires explicit recovery review. Existing replay/outbox state
is never removed or overwritten. No live provisioning command was executed.

Ten added tests cover a genuinely missing parent, actual OpenSSL/password-tool
provisioning, permissions, high-entropy distinct credentials, hashed password
files, repeat invocation with byte-identical credentials/SQLite, pre-existing
state, partial-runtime refusal, missing prerequisites, failed generation/retry,
symlink refusal and invalid ports. Two Server profile-selection unit cases also
verify loopback ports and rerun preservation using synthetic stubbed crypto;
those unit cases do not claim real certificate issuance.

## Documentation and repository references

The full Server interface is retained with correct paths into Gateway. The two
interface copies now describe durable atomic acceptance and persistent retries,
rather than the obsolete pre-outbox policy, and distinguish existing Server
storage from the Gateway-only module scope. Transport/payload behavior is unchanged.

`tools/check_links.py` is network-free and checks Markdown file/image/reference
links relative to each document against versioned/new-unignored paths. It fails
missing/escaping targets, ignores external URLs and does not validate heading
fragments. Ignored local evidence cannot hide a broken clone-only link. Three
repository-tool regressions cover path policies, relative resolution and runtime
artifacts masking missing versioned targets.

Current README, Server deployment and Pi instructions use the renamed repository
and proper component directories. [Historical report guidance](HISTORY.md)
distinguishes execution-time paths from current instructions. Original integration
and migration reports, commit history and measurements were not rewritten.
Historical refactor artifact references retain their exact paths as code rather
than links to private files absent from a clone. The original independent audit
is untouched.

## Secret scanning

`tools/security.py` combines tracked runtime/private filename rejection with
**Gitleaks 8.30.1** content scanning. Official Linux x64/arm64 archives have fixed
SHA-256 checksums; scanner version is checked, and download/scanner errors fail.
Default mode scans all reachable history; precommit mode scans the actual index
diff. GitHub checks out full history and uses only contents:read, with no real
application credentials. The existing Server filename gate remains operational.

The canary self-test constructs a nonfunctional synthetic token-shaped string
in memory and requires detection; known safe text and examples must pass. No
secret-bearing canary is committed. All scanner values/snippets are redacted
and suppressed; only outcome and forbidden filenames are emitted. No broad
allowlist was added. The root ignore policy retains its protections with one
narrow public `.env.cohosted.example` exception.

## Local executed verification

Commands (logs and synthetic reports retained privately):

```sh
# Gateway/: uses only a temporary sandbox
.venv/bin/python scripts/ci-test.py --reports <private-evidence>/gateway-reports
# Server/: separate existing Python 3.13 development venv
python -m ruff check server scripts tests
python -m pytest -q -m 'not integration'
docker compose config --format json
# Repository root
python3 tools/check_links.py
python3 -m unittest discover -s tools -p 'test_*.py'
python3 tools/security.py --self-test
# After explicit reviewed staging
python3 tools/security.py --staged
```

| Check | Actual result before publication |
| --- | --- |
| Gateway | **123 passed, 2 deselected**, 75.04 s: 95 unit (85 original + 10 provision), 25 broker integration, 3 stress |
| Server Ruff | PASS |
| Server unit | **52 passed, 14 deselected**, 0.40 s; real Docker integration deferred to isolated GitHub runner |
| Active Compose resolution | PASS: datn-server, host 127.0.0.1:8884 → internal 8883 |
| Offline repository tool regressions | **3 passed** |
| Internal Markdown links | **87 checked, 0 broken** before this report was added; final count recorded after report check |
| Gitleaks/self-test | PASS, pinned official download and positive synthetic detection, complete existing history clean |
| Installed systemd checks | NOT RUN, intentionally operational/opt-in |
| Physical Pi/ESP32/SD tests | NOT RUN, Milestone 04 |

The reviewed 34-file index passed Gitleaks staged-content scanning and
`git diff --cached --check` before the implementation commit. Final internal
link count is **91, with 0 broken**. GitHub execution is recorded below.

## Live data/environment preservation

A pre-change baseline captured installed service PIDs/start times, container IDs,
start times and mounts, credential/runtime hashes, plus a consistent online
Gateway SQLite backup. Only source/templates/tests/docs/CI have changed.

The live Gateway profile remains DATN-Server integration, Local 1883/upstream 8884,
with the same replay/outbox file and credential material. No test connects to
these ports or controls installed services. Existing Docker project datn-server,
all original volumes, credentials, Influx telemetry and Grafana remain in place.
Container mount comparison is normalized by source/destination because Docker
may return the same mounts in a different list order.

Post-test comparisons confirmed the same installed service PIDs/start times,
container IDs/start times, normalized mount definitions, and all runtime/config/
credential hashes. Gateway SQLite integrity was `ok`, pending **0**. The audit
remains byte-identical and untracked. All three user services are active; the four
long-running Server containers are healthy and influx-setup remains exited 0.
No reset, volume recreation, live credential generation, physical network change
or `docker compose down -v` was invoked against the VMware deployment. The
existing GitHub-hosted Server verifier retains cleanup of its own disposable
synthetic projects; no VMware volume is accessible to those runners.

## Modified files

- `.github/workflows/gateway-ci.yml`, `security.yml`: new workflows; Server CI
  remains unchanged.
- `Gateway/scripts/provision.py`, `ci-test.py`, `test.sh`: atomic safe provisioning
  and default isolated test execution.
- `Gateway/tests/conftest.py`, `brokers.py`, integration acceptance/audit tests,
  `unit/test_provision.py`, `pyproject.toml`: portable broker ownership and explicit
  systemd boundaries; no original meaningful test removed.
- `Server/scripts/provision.py`, `.env.example`, `.env.cohosted.example`,
  `tests/test_provision_profiles.py`: fresh deployment template selection.
- `.gitignore`, safe Gateway environment examples and `config/pi.toml`.
- Root/component README, Server deployment/interface, Gateway interface/Pi/refactor
  documentation, and new deployment/check/history guides plus this report.
- `tools/security.py`, `check_links.py`, `test_repository_checks.py`.

## Publication and CI results

[PR #6](https://github.com/ng-gbao/DATN/pull/6) is open against main, unmerged.
Implementation commit: `513c3750ba9b02f8da54d653882c585b647b9dc9`.
The final branch reference is `refs/heads/fix/repository-hardening`; a follow-up
records these verified results and small documentation clarifications. No force
push, history rewrite, repository setting change or merge was performed.

The local Git OAuth credential lacks the workflow-update scope. GitHub accepted
the uploaded objects but rejected the initial ref publication; the separately
authorized connected GitHub integration published the branch at the exact same
commit. No token scope was changed or permission bypassed. Subsequent normal
fast-forward documentation pushes use the existing Git credential.

| Workflow | Actual run/job | Result at implementation commit |
| --- | --- | --- |
| [Gateway CI](https://github.com/ng-gbao/DATN/actions/runs/43934999661) | 43934999661 / 133537164578 | **SUCCESS**, 123 passed / 2 systemd cases deselected, 77.40 s; report upload succeeded |
| [Server CI](https://github.com/ng-gbao/DATN/actions/runs/43934999510) | 43934999510 / 133537164851 | **SUCCESS**, Ruff, 52 unit passed, full 66 passed in 55.88 s, backup/restore, 200 unique actual Influx points, artifact upload |
| [Repository Security](https://github.com/ng-gbao/DATN/actions/runs/43935000001) | 43935000001 / 133537166066 | **SUCCESS**, all-reachable-history content scan, 124 tracked paths, synthetic detection, 3 checker regressions, 89 internal links clean |

All three runs target implementation SHA 513c375; logs were downloaded and test
counts inspected, rather than inferred from workflow presence. The documentation-only
follow-up triggers the same jobs again; current tip results are available in the
PR checks and are verified before declaring this task complete. Evidence includes
run/job JSON, complete CI logs, local JUnit/stress files, staged diff, original
source/audit backups and runtime baseline inventories in the private directory.
The original audit file was never added or included in a commit.

## Remaining limitations and Pi recommendation

The repository maintenance prepares the software engineering baseline for manual
review before Milestone 04. It does not establish real Wi-Fi/AP/STA behavior,
ESP32 time synchronization, ARM performance, microSD endurance or power-loss
protection. Two installed-systemd integration tests remain explicit operational
checks outside portable CI. Internal link checks do not fetch external URLs or
validate heading anchors.

After this PR is reviewed and merged, plan native Pi provisioning with protected
CA/accounts, deliberate VM LAN exposure/SAN/firewall review, backed-up persistent
replay/outbox state, source-only deployment and native Python dependencies. Then
schedule bounded physical TLS/security/outage/replay/Influx/Grafana verification
and resource/boot measurements. Do not copy the VM venv, tools or private test
runtime to Pi and do not begin physical deployment as part of Milestone 03.6.
