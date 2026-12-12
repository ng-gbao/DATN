# Independent DATN GitHub repository audit

**Verdict: PASS for migration integrity, with nonblocking follow-up findings.**
No critical/high migration defect, lost Server source, broken ancestry, tracked
runtime secret, or failing relevant CI job was found. This is a read-only audit;
none of the recommended changes below has been applied.

**Context correction:** a pre-merge decision is no longer possible. At audit time,
GitHub reports that PR #5 was already merged and the repository already renamed.
This report audits the recorded PR head and independently verifies the actual
merged main tree. The audit itself did not merge, rename, push, close, configure,
restart, provision credentials, or change persistent application data.

- Audit began 2026-11-17 Asia/Jakarta (2026-11-16 17:14 UTC).
- Requested old URL: `ng-gbao/DATN-Server`; actual canonical repository:
  [ng-gbao/DATN](https://github.com/ng-gbao/DATN), repository ID `1457002682`.
- Visibility **private**, owner **ng-gbao**, default branch **main**.
- [PR #5](https://github.com/ng-gbao/DATN/pull/5): **MERGED**, at
  `2026-11-16T17:07:56Z` / `2026-11-17 00:07:56 Asia/Jakarta`.
- Original base: `58079e13e0f07bf8d4dcc07a47b16be701fd0846`.
- Recorded PR head/local HEAD: `71656c121dd3f5be53c62808e1a6050ce16d85b8`.
- Actual remote main/merge: `d2a30379387842493f55e20ef2e415c8a88010b5`.
- Main tree and PR head tree are exactly identical:
  `7bcf1d1bdea367f4ca2951b90c1777df5eeac090`.

## Method and evidence provenance

GitHub CLI and Git were used directly: authenticated `gh repo view`, `gh api`,
`gh pr view/diff`, `git ls-remote`, an independent external bare clone, `git
ls-tree`, blob comparisons, history traversal and `git fsck --full`. The complete
PR patch, all 108 file-change records, branch metadata, PR timeline, workflow/job
metadata and complete job logs were downloaded read-only. Assertions below are
based on those objects/logs, not on the migration PR description or its report.

Protected evidence and isolated source snapshot:

`/home/shazy/.local/state/datn-audit/20261116T171518Z`

All isolated test files, caches and SQLite databases were created outside the
workspace. Existing Python/test tools were used without installing or changing
application dependencies. Gateway unit fixtures require a CA; only existing
**public** mock/Server CA certificates were copied to the isolated snapshot. No
password, token, private key, live environment file or runtime database was copied
into that snapshot. No credentials were generated. The direct-provision probe
explicitly forbade credential generation and failed before reaching it.

The sole workspace artifact created is this uncommitted report. Local application
files, Git refs/config/staged content, credentials, systemd configuration and Docker
containers/volumes were left unchanged. The external bare clone is outside DATN.

## Findings and recommended follow-up

### F1 — MEDIUM: Gateway tests are absent from GitHub CI

**Evidence:** `.github/workflows/server-ci.yml:24,46,58` runs every command from
`Server/`; its jobs invoke Server tests only. There is one remote workflow and
one job. None of the three relevant workflow runs executes `Gateway/tests`.

**Impact:** Server CI success does not protect Gateway validation, replay or
outbox behavior. This is a CI coverage gap, **not a failed repository migration**.
The independently rerun 85 Gateway unit tests pass.

**Recommendation:** add a separate Gateway unit job with `contents: read`,
GitHub-hosted runners, Python **3.13.5** (current AT25 asserts this exact version),
`working-directory: Gateway`, dependency/cache path `Gateway/requirements.lock`,
and `python -m pytest -q tests/unit`. Make CA/config fixtures self-contained in
temporary paths first; provide disposable test CA material or explicit test trust
configuration without real runtime credentials. Do not run `scripts/test.sh`,
service installers, or milestone operational scripts against a deployment from CI.
Broker integration should later use disposable processes, isolated ports/state,
and fixtures that do not control installed `simugw-*` units. Preserve the existing
Server job. Review the exact Python pin separately when upgrading compatibility.

### F2 — MEDIUM: fresh co-hosted deployment needs an explicit port/profile recipe

**Evidence:** `Server/.env.example:3` selects MQTT host port **8883**;
`Gateway/scripts/provision.py:36` creates the mock Server broker on **8883**;
`Gateway/config/datn-server.toml:5` targets the real Server on **8884**.
The root README describes the existing VM's overrides, but the fresh independent
component procedures do not apply those overrides automatically.

**Impact:** following both default fresh-install recipes on one host causes an
8883 bind conflict, and simply enabling the DATN profile targets an unconfigured
8884 endpoint. This is a fresh-deployment documentation/configuration gap; the
existing VM is configured correctly and is not affected by this audit.

**Recommendation:** document a co-hosted setup explicitly: retain the mock broker
on 8883, configure the Server's protected `.env` with `MQTT_PORT=8884`, install the
matching public CA, securely supply `DATN_MQTT_USERNAME`/`DATN_MQTT_PASSWORD`, then
install the processing drop-in. Add a safe integration environment example and
port checks. Separate-host deployments can deliberately choose other ports.
Never regenerate or overwrite the existing deployment's credentials to do this.

### F3 — LOW: direct Gateway provisioning fails before creating its parent path

**Evidence:** `Gateway/scripts/provision.py:11` calls
`runtime.mkdir(exist_ok=True, mode=0o700)` for `.local/runtime` without
`parents=True`. `Gateway/docs/DEPLOY_PI.md:46–49` suggests calling this script
for a fresh distro-backed testbed. In an empty external test directory the
credential-blocked probe raised `FileNotFoundError` for `.local/runtime`, with
credential generation never reached.

**Impact:** that direct fresh-testbed entry point fails. The normal VM bootstrap
creates `.local/downloads` first, so the documented bootstrap path avoids it.
The existing provisioned Gateway is unaffected.

**Recommendation:** create/validate the parent directory before direct
provisioning or make the script create it safely. Also validate prerequisites
before its credentials sentinel is written, so interrupted first-time setup has
an explicit recovery procedure. No provisioning was attempted on the live runtime.

### F4 — LOW: Server interface document contains 17 broken relative links

**Evidence:** `Server/SERVER_INTERFACE.md:26–30,69,76–78,118–121,156` links to
paths such as `../src/gateway/mqtt.py`, `../config/common.toml`, `SRS.md` and
`../scripts/receiver.py`; they do not exist relative to `Server/`. The file is
byte-identical to `Gateway/docs/SERVER_INTERFACE.md`, where those links resolve.
It also remains byte-identical to the original Server interface document, so
this is retained documentation debt rather than lost contract content.

**Recommendation:** make one interface document canonical and link to it, or
update the Server copy to point to `../Gateway/src/...`, `../Gateway/config/...`
and `../Gateway/docs/SRS.md`. Keep normative contract text synchronized.
Generated `.local/...` evidence links were classified separately, not as source
loss; those files are intentionally excluded from fresh clones.

### F5 — LOW: post-rename documentation and local remote refs are stale

**Evidence:** root `README.md:19–20` still says renaming is future work;
`Server/docs/DEPLOYMENT.md:16` uses the old clone URL. The local `origin` remains
`https://github.com/ng-gbao/DATN-Server.git`, local `main`/cached `origin/main`
remain at `58079e1`, and cached `origin/migration/datn-monorepo` still exists.
Actual remote branch enumeration contains only `main`; GitHub's timeline records
head-branch deletion at `2026-11-16T17:12:17Z`.

**Impact:** old URLs redirect successfully, but local ahead/behind 0/0 compares
stale tracking data. It does not mean the remote migration branch still exists.
The local working tree matches all 108 remote head files byte-for-byte and also
matches the merged main tree.

**Recommendation:** in a later authorized maintenance step, update the canonical
URL, fetch/prune, and fast-forward the local main reference before checking it
out. Avoid temporarily checking out the old pre-migration root tree while live
services use `Server/` and `Gateway/`. Update current deployment documentation;
keep historical reports historical. This audit changed no remote URL or refs.

### F6 — LOW: CI's secret gate checks filenames, not secret contents

**Evidence:** `.github/workflows/server-ci.yml:49–55` checks `git ls-files` against
a path regex. It cannot detect a token embedded in an ordinary source file and
covers fewer filename forms than the full ignore policy.

**Impact:** this is a future CI coverage gap; the independent content and history
scans below have **zero findings** for the actual audited repository.

**Recommendation:** retain the filename gate and add a content secret scan with
redacted output and appropriate PR/history scope. Do not make live credentials
available to CI for scanning.

## Remote metadata, branch and PR verification

| Check | Independently observed result |
| --- | --- |
| Authentication/access | `gh` authenticated as ng-gbao; private repo, PR, refs, objects and Actions logs readable |
| Owner/name | `ng-gbao/DATN`; old DATN-Server URL redirects to this same repository |
| Visibility/default | Private / main |
| Current remote branches | Only `main` at `d2a30379387842493f55e20ef2e415c8a88010b5` |
| Historical migration branch | PR head recorded as migration/datn-monorepo at `71656c1`; branch subsequently deleted |
| Local migration commit | Exact full SHA matches the PR head; every tracked source byte matches remote |
| PR base | main at `58079e13e0f07bf8d4dcc07a47b16be701fd0846` |
| PR status | Merged/closed, not an open pre-merge PR |
| Mergeability | API null/UNKNOWN after merge; this is not evidence of a conflict |
| Actual merge | Parents exactly original base and recorded head; resulting tree exactly equals head |
| Local working tree before audit | Clean, on migration/datn-monorepo; cached refs were not fetched/updated |

## Complete tree and history review

Resulting tracked top level:

```text
DATN/
├── .gitattributes
├── .github/workflows/server-ci.yml
├── .gitignore
├── README.md
├── Server/
├── Gateway/
├── Node/README.md
└── docs/
    ├── INTEGRATION_REPORT.md
    └── MONOREPO_MIGRATION.md
```

`.git/` is local metadata, never a tracked tree entry. The local workspace has one
repository root at `/home/shazy/DATN`; the audit clone is external.

- **108 tracked files**, PR status counts **68 added / 37 renamed / 3 modified**.
- All **40 original Server tracked paths** are represented, mapped under
  `Server/` except the root workflow. No mapping is missing.
- Only four mapped original files differ: the workflow, Server README, Compose
  and deployment guide. They were reviewed as full blob-to-blob diffs.
- Compose's only content change is top-level `name: datn-server`; Server
  application modules, tests, requirements, Dockerfile, broker policy, dashboards,
  token provisioning and backup/verification code are preserved byte-for-byte.
- Original root README and ignore policy remain represented in Server; new root
  files serve the monorepo. Git rename heuristics match some identical contract
  and empty files to Gateway, but both required destinations actually exist.
- There are no obsolete root `server/`, `scripts/`, `tests/`, `grafana/`,
  `mosquitto/`, Dockerfile or Compose application copies.
- No tracked nested `.git`, Git submodules/gitlinks, symbolic links, case-folded
  path collisions, unsafe link targets or unexpected executable modes were found.
- The original root integration report was compared directly with bytes in the
  actual pre-migration workspace archive and is unchanged; the full report is
  present, not merely a pointer.
- All **9 original Server commits and their merge parents** are reachable from
  current remote main. Main has **12 commits**: 9 original, 2 migration, 1 merge.
- Original merge commits `b2cd386`, `beafc44`, `58079e1` and their branches remain
  in the graph. Remote object consistency passes `git fsck --full`.
- PR timeline contains no head/base force-push event. Preserved hashes and exact
  merge parentage provide no evidence of history rewriting. The API cannot prove
  every ref update that might ever have occurred outside its retained evidence.

## Workflow review and actual execution evidence

Only `.github/workflows/server-ci.yml` exists. YAML parsing and semantic path
assertions pass; GitHub accepted and executed it successfully on all three
relevant revisions. No separate actionlint executable was available or required
for the observed run evidence.

- Triggers: pull requests targeting main, pushes to main, manual dispatch.
- Permissions: `contents: read`; GitHub-hosted Ubuntu 24.04, no deployment runner
  or production environment credentials.
- Python: host tests use the 3.13 series; Server image pins Python 3.13.9.
- Runs default to `Server/`; install reads its requirements-dev.txt, which
  includes requirements.txt. Ruff checks `server scripts tests`; unit pytest
  selects `not integration`.
- Pip cache references `Server/requirements.txt` and requirements-dev.txt.
- `RUN_INTEGRATION=0` by default; `scripts.verify` explicitly enables it only in
  a source copy with unique `datn-verify-*` project/image, isolated credentials,
  ports, org and bucket. The top-level Compose name is overridden deliberately
  for that synthetic project. Local services are not referenced.
- Docker build context is the copied Server directory, containing requirements,
  Dockerfile, server and scripts. No obsolete root Server build context is used.
- Artifact: `synthetic-load-result` from `Server/work/load-result.json`; upload
  succeeds. No real runtime files are uploaded.

| Workflow/run | Run head SHA | Job ID/conclusion | Log-supported tests |
| --- | --- | --- | --- |
| [Server CI 43910187280](https://github.com/ng-gbao/DATN/actions/runs/43910187280) | `7666d4946ba4e58ed6c75de564daa318c9dedbe0` | 133449670559 / success | 50 unit passed; full 64 passed in 58.03 s |
| [Server CI 43910884332](https://github.com/ng-gbao/DATN/actions/runs/43910884332) | `71656c121dd3f5be53c62808e1a6050ce16d85b8` | 133452150867 / success | 50 unit passed; full 64 passed in 53.12 s |
| [Server CI 43915090646](https://github.com/ng-gbao/DATN/actions/runs/43915090646) | `d2a30379387842493f55e20ef2e415c8a88010b5` | 133466958743 / success | 50 unit passed; full 64 passed in 56.15 s |

All jobs are named **Lint, unit and live integration tests**. Every recorded step
succeeded, including lint, filename secret gate, isolated Docker suite, backup/
restore, bounded load, artifact upload and cleanup. No failed, skipped or cancelled
jobs/steps occur in these three runs. The 14 tests deselected by the unit command
run later in the full 64-test suite; they are not missing CI coverage.
Each load log records **200 unique messages / 200 stored Influx points**.
The actual tests query Influx, rather than treating PUBACK as persistence.

PR runs test GitHub's synthetic merge checkout, not a detached head directly.
The logs and GitHub Git-object API were checked explicitly:

- Initial PR checkout `f9c47625ada44cb267f0fc129cce0093194681d7`, tree
  `02c4335cd0483cc0d09761de06c8f8460ff4b7cf`, equals restructuring tree.
- Final PR checkout `049e8991a365f573cb1e163c9cd28e60d0703672`, tree
  `7bcf1d1bdea367f4ca2951b90c1777df5eeac090`, equals final head/main tree.
- Main-push checkout is exactly `d2a30379387842493f55e20ef2e415c8a88010b5`.

Gateway tests are **not included** in those 64 Server tests; see F1.

## Security and ignore audit

- **Gitleaks 8.30.1** on the fresh remote tree: exit 0, **0 findings**.
- Gitleaks on the fresh remote clone's complete reachable history (12 commits),
  including PR additions and original Server history: exit 0, **0 findings**.
- In-memory comparison with **10 distinct local live credential values** against
  remote tracked blobs: **0 matches**. Values were never printed or reported.
- Additional private-key header and SQLite file-signature checks: **0 matches**.
- No tracked `.env` runtime files, MQTT/Grafana/Influx credentials, key material,
  SQLite/WAL/SHM, logs, archives, venvs, .tools or generated runtime state exist.
  The tracked `Server/.env.example` contains non-secret example settings.
- Root and both component ignore policies were tested using the fresh remote
  files with `git check-ignore --no-index`. Runtime env variants, credentials,
  private keys, Gateway state/WAL/SHM/logs, venv/tools, Server work/backups and
  private-key filenames are excluded. Safe `.env.example`, public TOML, lockfile
  and Node README remain trackable.
- No generated certificate or blob containing private TLS material was found.
- Actual remote visibility is private; it was not inferred from the PR text.

No secret leak requiring value redaction/remediation was discovered. Scanner
results are bounded evidence, not a claim that filename ignores alone prevent
all future leaks; F6 records that CI gap.

## Server component audit

Compose parses successfully from the isolated fresh `Server/` with no live .env.
Its default project is exactly **datn-server**, five service definitions and seven
explicit named volumes. CLI/project-env overrides remain available for isolated
tests. Relative build context is `Server/`, Dockerfile COPY sources exist there,
and image commands/imports use `/app/server` and `/app/scripts` consistently.

All six source/config bind mounts resolve to tracked files/directories under
Server: Mosquitto config/ACL/start and Grafana start/provisioning/dashboards.
All eight file-secret definitions resolve under `Server/secrets/`; their absence
from a fresh clone is intentional and addressed by first-time provisioning.
`.env.example`, startup scripts and file-based credential references are present.

MQTT is authenticated TLS, minimum TLS 1.2, with separate publish-only Gateway
and read-only consumer roles. The consumer uses the proper CA, persistent MQTT
session and manual QoS1 acknowledgement after its SQLite inbox transaction.
Influx data/config, consumer state/tokens, Grafana data/tokens and broker data use
named volumes. Grafana's read token is injected at runtime; no token appears in
provisioning YAML. Dashboard provider points to the mounted path, with 17 panels.
The one-shot setup checks existing scoped authorizations before creating missing
ones; no setup or credential-generation script was executed in this audit.

Deployment commands correctly enter `DATN/Server`. Provisioning refuses existing
secrets/.env. Backup restore refuses existing target volumes, and the isolated
verification runner selects its own project rather than production. These scripts
were inspected, not executed against the live stack. No nesting-induced Server
runtime path error was found. Fresh co-hosted port instructions need F2.

## Gateway component and fresh-clone audit

Verified presence and implementation mapping:

| Capability | Remote evidence |
| --- | --- |
| Processing and edge security | processing.py, ingress.py, schema, whitelist, topic identity, strict JSON/types/ranges, timestamp checks and per-device token buckets |
| MQTT and verified upstream TLS | mqtt.py, config.py, Local/Server ACLs, per-role environment-variable credential names |
| Replay protection | outbox.py shared SQLite replay keys, case-insensitive lookup, minimum 600 s TTL |
| Milestone 03 durable outbox | atomic replay+payload acceptance, WAL/FULL synchronous, file-owner lock, bounded capacity/backpressure, persisted retries and deletion after confirmed PUBACK |
| Milestone 02 integration | datn-server.toml and verify-datn-integration.py, sibling ROOT.parent / Server |
| Reliability verification | verify-durable-outbox.py, opaque private relay, isolated child state, unit crash-window tests |
| Deployability | bootstrap/provision/launchers, common/vm/datn-server/pi profiles, user installer, Pi systemd template, DEPLOY_PI.md |
| Tests | 85 unit and 30 broker/integration/stress cases, 115 collected total |

All executable/config source was searched for `/home/shazy/DATN_VMware`: **none**.
Those references remain only in six historical/report Markdown files. The Pi
profile's `/opt/simugw`, `/etc/simugw`, `/var/lib/simugw`, `/var/log/simugw` and
example hostname are explicit deployment targets/placeholders, not stale VM paths.
Relative launchers change into Gateway, and live integration scripts resolve the
actual sibling `Server/` rather than DATN-Server.

A fresh clone contains the source, policy, schemas, dependency lock, VM bootstrap,
mock generators and reviewed deployment templates needed to provision a standalone
VM testbed. It intentionally lacks credentials, CA/private runtime files, state,
venv and broker binaries. It is not a ready-to-run production integration clone:
real CA/accounts and the DATN environment/drop-in require secure local setup,
with F2 and F3 addressing remaining fresh-install rough edges.

The VM bootstrap's extracted-package fallback is Ubuntu-specific. Provision.py
also hardcodes the bundled `x86_64-linux-gnu` library directory at line 18, whereas
the broker launcher determines the architecture dynamically. Pi instructions
correctly require distro Mosquitto and a new native venv, not copying those VM
binaries; bundled ARM fallback/physical Pi operation is not established by this
audit. Raspberry Pi and actual ESP32 firmware execution remain unverified hardware
work, as the documentation already states.

No GitHub evidence independently establishes the earlier claimed 115-test live
Gateway run. This audit independently reran 85 unit cases and collected all 115;
it did not rerun the 30 service/broker/stress cases because the supplied runner
controls installed systemd services. It also did not run milestone scripts that
restart processing or add production telemetry.

## Cross-component contract compatibility

| Contract | Independently checked result |
| --- | --- |
| MQTT | Both use MQTT 3.1.1 and QoS1; telemetry retain=false; Server rejects retained/wrong-QoS deliveries |
| Topics | Node node/<device_id>/data; local subscription node/+/data; forward gateway/forward, with matching ACLs |
| TLS | Gateway requires TLS with CA/hostname verification; Server requires trusted TLS, no plaintext fallback |
| Devices | node_01 / node_02 agree in schema, whitelist and Server validation |
| Forward JSON | Exactly gateway_id, device_id, message_id, timestamp, processed_at, measurements |
| UUID | RFC4122 UUIDv4; case-preserving source payload, case-insensitive/lowercase replay and Server dedup keys |
| Time | UTC Z source timestamp preserved; processed_at is milliseconds; Server retains original source fields and uses event time for Influx |
| Measurements | All six names, device assignments and min/max ranges match exactly; integral Node 02 JSON floats are accepted consistently |
| Offline delivery | Gateway checks freshness at acceptance; Server intentionally adds no receipt-time freshness rejection to delayed outbox delivery |
| Replay/dedup | Pending outbox protects IDs beyond normal replay TTL; Server first-payload-wins durable inbox handles duplicate forwarding |

A separate isolated audit harness executed **84 valid Gateway-to-Server cases**:
both devices, all seven nonempty field subsets per device, min/mid/max boundaries,
upper/lower UUIDs, integral Node 02 floats and source fractions of 0/1/6/9 digits.
Every Gateway output passed actual Server validation and deterministic line
encoding. An additional **84 Gateway case-replay checks** and **84 Server
case-dedup checks** passed. Gateway temporary outbox drained to zero. The synthetic
inbox stayed external with 84 pending rows because no Influx writer/network was
started; this is not the deployment's inbox.

Delivery boundaries are explicit: Local MQTT PUBACK does not prove Gateway SQLite
acceptance (automatic ACK/clean-session ingress), upstream PUBACK does not prove
Influx persistence, and QoS1 permits duplicates. Durable acceptance and Server
idempotence are represented correctly; no exactly-once guarantee is justified.

## Independent test and runtime observations

| Check | Result |
| --- | --- |
| Fresh remote object consistency | PASS, git fsck --full |
| Python static syntax | PASS, 47 source/test Python files |
| Shell syntax | PASS, 7 shell files |
| YAML/workflow semantics | PASS, parsed and path/permission/trigger assertions checked |
| Fresh-source Compose resolution | PASS, correct Server context/mounts/project |
| Server Ruff | PASS, existing tool used against remote snapshot |
| Server isolated unit tests | PASS, 50 passed / 14 live deselected, 0.46 s |
| Gateway isolated unit tests | PASS, 85 passed, 5.02 s |
| Gateway collection | PASS, 115 cases present; 30 operational cases not executed |
| Independent cross-component cases | PASS, 84 validation/encoding + 84 replay + 84 Server dedup checks |
| Direct fresh provisioning probe | Reproduced F3 without reaching credential generation |
| Remote tree/history secret scans | PASS, 0 findings |

Read-only `systemctl show` and filtered Docker inspect additionally observed:
three Gateway services active with `/home/shazy/DATN/Gateway` working directories;
consumer/Grafana/Mosquitto/InfluxDB healthy; influx-setup exited 0; project
`datn-server`; all inspected bind sources under `/home/shazy/DATN/Server`.
These are current health/path observations, not an independent proof of historical
telemetry preservation or a newly executed live end-to-end workload.
No runtime command that starts/stops/reconfigures a service was issued.

## Evidence index and disposition

Private evidence files include:

- remote-metadata.json, remote-branches.json, pr.json, pr-timeline.json,
  pr-files.json and complete pr.diff.
- external remote.git, remote/base/main tree inventories and tree-history-audit.json.
- workflow-runs.json, jobs-<run>.json, complete job logs, ci-checkout-commits.json.
- secret-scan-summary.json and redacted Gitleaks tree/history reports.
- static-audit.json, ignore-audit.txt, compose-resolved.json.
- gateway/server unit logs and JUnit, gateway-collection.log, contract-audit.json,
  credential-blocked provision-probe.log and runtime-observation.json.

**Disposition:** the actual merged monorepo preserves the expected source tree
and original history, passes current Server CI, has independently passing isolated
unit/contract checks, and contains no detected secret/runtime artifacts. There
is no merge or rename action left for this request: both already happened before
the audit. Address F1/F2 as the next CI/deployment improvements and F3–F6 as
maintenance follow-ups. No changes were committed, pushed or applied to the
application/runtime as part of this audit.
