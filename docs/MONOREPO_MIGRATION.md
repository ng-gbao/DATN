# DATN monorepo migration

Executed on 2026-11-16 in `/home/shazy/DATN` (Ubuntu VMware guest).
Local migration and runtime regression: **PASS**. GitHub publication is recorded
in the publication section below. No repository rename or PR merge is performed.

## Directory layout

Before (directories had already been moved physically):

```text
/home/shazy/DATN/
├── Gateway/                  # no Git repository; completed Milestones 02/03
├── Server/
│   ├── .git/                 # original DATN-Server repository, main
│   └── .github/workflows/server-ci.yml
└── docs/INTEGRATION_REPORT.md
```

After:

```text
/home/shazy/DATN/
├── .git/                     # the original repository metadata
├── .gitattributes
├── .gitignore
├── .github/workflows/server-ci.yml
├── README.md
├── Server/                   # original source, .env and secrets retained locally
├── Gateway/                  # source plus ignored existing runtime/toolchains
├── Node/README.md            # future ESP32 firmware
└── docs/
    ├── INTEGRATION_REPORT.md # original report preserved byte-for-byte
    └── MONOREPO_MIGRATION.md # this complete report
```

There is exactly one `.git` directory in the workspace, at the root. Runtime
files stay in place but are excluded from Git.

## Initial Git inspection and strategy

- Original `Server/` was clean, with no staged/unstaged/untracked source changes,
  no stash, no tags, no custom Git hooks and no additional local branches.
- Original branch: `main`, tracking `origin/main`, ahead/behind 0/0.
- Original HEAD and remote main:
  `58079e13e0f07bf8d4dcc07a47b16be701fd0846`.
- All **9 original commits**, including merge commits, passed `git fsck --full`.
- Remote: `https://github.com/ng-gbao/DATN-Server.git`; connected GitHub confirmed
  private visibility, default branch `main`, and the same main SHA.
- The complete original `.git` directory was moved from `Server/` to the root.
  No `git init`, history filtering, rebase, reset, amend or force push was used.
  Missing author identity was set only in repository-local config, using the
  connected account's GitHub no-reply identity; global Git settings were untouched.
  The index was rebuilt with `git read-tree --empty` followed by an explicit
  reviewed source-path list. Files were not staged recursively without review.
- Server source remains under `Server/`; only its workflow moves to root
  `.github/workflows/`. Gateway is imported as source, tests, scripts, safe
  configuration, specifications and authored reports. Node is a placeholder.
- Historical commits retain their original root paths. For example:
  `git show 58079e1:server/consumer.py`. New commits use `Server/server/consumer.py`.
- Final commit reference: `refs/heads/migration/datn-monorepo` (the branch tip
  includes this report). The restructuring SHA is added after commit creation.

## Recoverable backups before mutation

Protected backup directory (0700):

`/home/shazy/.local/state/datn-migration/20261116T162927Z`

The initial backup was established before editing Git metadata, configuration or services:

- `workspace-before.tar.gz`: complete workspace, including original `.git`,
  Gateway toolchains/runtime, credentials and existing reports.
- `server-history.bundle`: all original refs/history, verified by `git bundle verify`.
- `systemd-before.tar.gz`, unit text and complete container/volume inspection.
- `gateway-replay.sqlite3`: online SQLite backup API snapshot, integrity checked;
  42 replay rows and 0 pending outbox rows.
- Native online Influx backup (`influx-native.tar.gz`) and full baseline telemetry
  query, plus consistent SQLite snapshots of consumer inbox and Grafana database.
- `volumes-cold/`: verified cold archives of all **8 original volumes**, made
  after stopping writers and before replacing any container. Archive manifests
  retain UID, GID, modes and sizes; SHA-256 checksums accompany all archives.
- Post-regression native Influx and Gateway SQLite snapshots also retain the
  final state including added synthetic telemetry.
- Private evidence includes bind-content comparisons, original Git refs/history,
  configuration inventories, secret checksums and regression logs. No backup,
  credentials or raw sensitive evidence is committed.

Docker's `cp` API could not reopen obsolete bind sources after the directory
move. Content was instead read inside running containers and compared in memory:
all **16 active bind mounts** matched the new host files byte-for-byte. The exited
setup container's secret was also retained in the workspace backup. No old-path
symlink or empty replacement secret was introduced.

## Changed source and documentation

| Paths | Change |
| --- | --- |
| `.git/` | Original metadata relocated; ancestry preserved |
| `.gitignore` | Root exclusions for secrets, environment files, private TLS, venvs, tools, databases/WAL/SHM, runtime data, logs, private evidence, backups, caches and build output; safe `.env.example` retained |
| `.gitattributes` | Preserve intentional Markdown hard breaks without whitespace warnings |
| `README.md`, `Node/README.md`, this report | Architecture, independent operations, future firmware and complete migration record |
| `.github/workflows/server-ci.yml` | Workflow relocated and adapted to Server subdirectory |
| `Server/**` | Original source moved under component directory; application/tests/TLS/ports unchanged |
| `Server/compose.yaml` | Added top-level `name: datn-server` |
| `Server/docs/DEPLOYMENT.md` | Monorepo clone/subdirectory commands, stable project and bind-mount guidance |
| `Gateway/**` | Existing completed Milestones 02/03 imported with private runtime excluded |
| `Gateway/scripts/verify-datn-integration.py`, `verify-durable-outbox.py` | Sibling Server location changed to `ROOT.parent / 'Server'` |
| `Gateway/scripts/outbox_test_support.py` | Removed an extra blank line at EOF; no behavior change |
| `Gateway/README.md`, `Server/README.md` | Explicit component working directories, current test count, sibling reference and existing-runtime deployment guidance |

The original root integration report is byte-identical to its pre-migration
SHA-256 recorded in the private initial manifest. Server source bytes differ
from its original HEAD only in Compose, README and deployment documentation; the workflow
is separately relocated/updated. Gateway application processing code is unchanged.

## Gateway service and path migration

Installed units under `/home/shazy/.config/systemd/user/`:

- `simugw-local.service`: WorkingDirectory and broker launcher use
  `/home/shazy/DATN/Gateway` and `scripts/broker.sh local`.
- `simugw-server.service`: same root, `scripts/broker.sh server` (mock TLS broker).
- `simugw-processing.service`: same root and `scripts/run.sh`.
- `simugw-processing.service.d/20-datn-server.conf`:
  EnvironmentFile `/home/shazy/DATN/Gateway/.local/runtime/datn-server.env`;
  cleared/replaced ExecStart selects `scripts/run.sh --config config/datn-server.toml`.

The protected generated unit copies in `Gateway/.local/systemd/` were updated
as well. `Gateway/.local/runtime/local.conf` and `server.conf` now resolve their
password, ACL, certificate and private-key paths under the new root. Existing
venv launcher shebangs and activation paths were relocated without rebuilding or
changing Python/dependencies. No credentials were generated or replaced.

Runtime paths remain relative to the new WorkingDirectory:

| Purpose | Path |
| --- | --- |
| Main runtime environment | `.local/runtime/gateway.env` |
| Active Server profile | `config/datn-server.toml` |
| Integration credentials | `.local/runtime/datn-server.env` |
| Trusted Server CA | `.local/runtime/datn-server-ca.crt` |
| Replay and durable outbox | `.local/state/replay.sqlite3` (same file) |
| Integration logs | `.local/logs/integration-gateway.jsonl` and summary |
| Mock broker TLS material | `.local/runtime/server.crt`, `server.key`, `mock-ca.crt` |

Processing was stopped first and its replay/outbox rows compared exactly against
the SQLite backup before restarting either broker. Both brokers needed restart
to reload relocated paths. After daemon-reload all three services were started
and confirmed active. Current process cwd and argv confirm the new directory and
DATN integration profile. Both Local MQTT and upstream TLS report connected/ready,
Local subscription is ready, and SQLite `integrity_check` is `ok`, pending 0.

All 42 original replay rows survived the path transition exactly. Subsequent
bounded tests exercise the existing application TTL cleanup; expired entries
may naturally disappear when new messages are accepted. No SQLite reset,
truncation, replacement, or manual deletion was performed. Live restart replay
and isolated crash/recovery tests pass.

Absolute-reference audit covered workspace source/configuration, generated runtime,
venv/tool launchers and installed user units/drop-ins, plus user configuration and
systemd/cron directories. Active files have **no** old workspace references.
Old paths remain only as historical evidence in `Gateway/docs/AUDIT.md`,
`REFACTOR.md`, `REBOOT_TEST.md`, `DURABLE_OUTBOX_REPORT.md`, the original root
integration report, and ignored historical logs/backups/cache evidence. They are
not executed configuration. The initial generated-evidence inventory identified
448 Gateway runtime/evidence files containing historical old paths.

## Docker Compose project, mounts and ownership

`Server/compose.yaml` fixes `name: datn-server`. Every inspected container remains
labelled `com.docker.compose.project=datn-server`; current working-directory labels
and bind sources point to `/home/shazy/DATN/Server`. No project `server` was created.
Explicit `-p`/`COMPOSE_PROJECT_NAME` remains available for isolated CI/restore work.

All five containers required recreation because their existing binds referenced
`/home/shazy/DATN_VMware/DATN-Server`, which no longer exists. After validated native
and cold backups, only this project was stopped/recreated with:

```sh
cd /home/shazy/DATN/Server
docker compose up -d --no-build --force-recreate --wait --wait-timeout 180
```

No image rebuild, volume removal, volume recreation, `down -v`, database reset or
credential regeneration was performed. Existing named volumes remain:

- `datn-server_mosquitto-data`
- `datn-server_influx-data`, `datn-server_influx-config`
- `datn-server_consumer-state`, `datn-server_consumer-token`
- `datn-server_grafana-data`, `datn-server_grafana-token`

The original anonymous Mosquitto `/mosquitto/log` volume was also retained, with
its exact original identity recorded privately. All eight volume identities match
before/after. Existing volume ownership was preserved, with original UID/GID/modes
recorded in cold archive manifests; no application-volume chown was performed.

Bind coverage: Mosquitto config/start/ACL and TLS/password file secrets;
Influx bootstrap password/token; consumer CA/password; setup token; Grafana
start script, complete provisioning/dashboard directories and password. Every
new bind source exists under the moved Server directory. The existing `.env`
is untouched. All Server secret files and both scoped service-token bytes compare
unchanged after recreation. Setup reused the existing scoped tokens and exited 0.

Published ports are unchanged: MQTT TLS `127.0.0.1:8884` → 8883 and Grafana
`127.0.0.1:3000` → 3000. InfluxDB has no host-published port. Final health:
consumer, grafana, mosquitto, influxdb **healthy**; influx-setup **exited 0**.

## GitHub Actions

The existing Server workflow is now `.github/workflows/server-ci.yml`:

- Shell steps default to `working-directory: Server`.
- Pip cache dependencies use `Server/requirements*.txt`.
- Lint and unit tests execute against the actual Server source.
- The tracked-secret gate examines the whole monorepo, including Gateway runtime
  exclusions; synthetic-load artifact path is `Server/work/load-result.json`.
- `RUN_INTEGRATION=0` for ordinary steps. `scripts.verify` explicitly enables
  integration only within its copied, uniquely named `datn-verify-*` stack, with
  synthetic credentials, loopback ports and isolated volumes on `ubuntu-24.04`.
- Existing PR/main-push/manual triggers, timeout, least-privilege contents access,
  lint/unit/live/backup-restore/bounded-load behavior remain.
- No CI accesses this VM or its credentials. Gateway broker/systemd tests remain
  local because they intentionally control installed user services. No unsafe
  Gateway CI job was added. Gateway unit tests remain runnable independently.

## Executed regression verification

| Verification | Result |
| --- | --- |
| Original Git object consistency, history inclusion and sole root repository | PASS: all 9 original commits retained |
| Server Ruff lint | PASS |
| Server unit suite, `python -m pytest -q -m 'not integration'` from Server | PASS: 50 passed, 14 live tests deselected |
| Gateway full `bash scripts/test.sh`, Python 3.13.5 | PASS: 115 tests, 80.02 seconds; includes unit, real broker/ACL/TLS, service/replay, durable outbox and three bounded 60-message mock stress cases |
| Gateway dependency `pip check` | PASS |
| Milestone 02 `verify-datn-integration.py` | PASS: 30 checks; 20 unique persisted messages, 118 field rows, 26 rejected IDs absent, verified TLS/auth/ACL, replay after service restart, Server deduplication, bounded rate limit and reconnect |
| Milestone 03 `verify-durable-outbox.py` | PASS: 11 checks; 43 new unique messages, 258 field rows; normal delivery, offline queue 12 then 16, graceful/SIGKILL recovery, queue drain without Node retry, uncertain PUBACK, capacity refusal/recovery and durable replay |
| Actual Influx persistence and data contract | PASS: values, timestamps, metadata, unique IDs and full baseline subset checked, beyond MQTT PUBACK |
| Grafana authenticated datasource and real dashboard queries | PASS: 17 panels return data in both milestone runs |
| Consumer durable inbox/status | PASS: 238 delivered, 0 pending, 0 quarantined after bounded tests |
| Final Gateway services/profile/TLS/outbox | PASS: 3 active, DATN profile, both connections ready, SQLite integrity ok, pending 0 |
| Final Server services | PASS: 4 healthy; setup exit 0 |
| GitHub-hosted Server CI on restructuring commit | PASS: lint, secret gate, all 64 tests in 58.03 seconds, offline backup/restore, 200 unique Influx points and artifact upload |

Server's 14 production-disruptive Docker tests were deliberately not invoked
against this VMware project. Their full isolated execution remains in the
existing GitHub-hosted workflow and passed all 64 cases, including those 14
live tests, in its isolated environment; its run is linked under publication.
No unbounded workload or real ESP32/Pi hardware test was performed.

Commands used (credentials never passed from the host as arguments):

```sh
# From Gateway/
bash scripts/test.sh
PYTHONPATH=src .venv/bin/python scripts/verify-datn-integration.py
PYTHONPATH=src .venv/bin/python scripts/verify-durable-outbox.py
# From Server/, using a separate external Python 3.13 development venv
python -m ruff check server scripts tests
python -m pytest -q -m 'not integration'
```

Private evidence locations:

- `/home/shazy/.local/state/datn-migration/20261116T162927Z/gateway-regression.log`, `server-lint.log`, `server-unit.log`.
- `Gateway/.local/reports/milestone02-20261116T163533Z/result.json`.
- `Gateway/.local/reports/milestone03-20261116T163604Z/result.json`.
- `/home/shazy/.local/state/datn-migration/20261116T162927Z/data-preservation.json`, baseline/final CSV and inbox snapshots.

## Existing data preservation evidence

Before migration: **174 unique persisted messages / 1,032 Influx field rows**;
consumer inbox 174 rows. Immediately after container recreation, all counts
were identical and every canonical `(measurement,time,field,value,device,
gateway,message)` row and every original inbox row compared unchanged.

After all bounded regressions: **238 unique messages / 1,412 field rows**, consumer
inbox 238. All 1,032 original field rows and all 174 original inbox rows remain
unchanged. The increase is retained synthetic regression telemetry; nothing was
purged. Grafana's persistent volume, login credentials, provisioning and dashboard
remain available. Original Gateway state was backed up and preserved, and its
pending queue was empty both before and after migration.

## Secret and staging audit

- Original tracked Server paths contained no credentials/runtime databases.
- Explicit source allowlist used for staging; `.env.example` remains tracked.
- `git check-ignore` verified Server `.env` and private TLS, Gateway runtime DB,
  WAL, venv and tools are excluded. Runtime states/logs/reports, backups and all
  secret directories remain local.
- Actual index content scanned against **12 distinct live credential values**
  loaded only in memory, including MQTT accounts, Influx bootstrap/scoped tokens
  and Grafana credentials. Also checked private-key headers, SQLite signatures
  and forbidden runtime paths: **0 findings**.
- **Gitleaks v8.30.1**, archive checksum verified: actual staged diff
  (`git --pre-commit --staged`) **0 findings** and complete original Git history
  (`git --log-opts=--all`) **0 findings**, redaction 100%.
- The complete index is scanned again after this report and any publication
  updates, before each commit. No credential values appear in this report.
- `git diff --cached --check` passes; intentional Markdown hard line breaks use
  the root attributes rule. Git ignored/tracked inventories are reviewed again
  after the final commit.

## Publication and commit references

Migration branch: `migration/datn-monorepo`, target `main` in the existing private
`ng-gbao/DATN-Server` repository. Original main remains unchanged. Publication
outcome is **PASS**: branch published and [PR #5](https://github.com/ng-gbao/DATN-Server/pull/5)
is open against `main`, unmerged. Restructuring commit:
`7666d4946ba4e58ed6c75de564daa318c9dedbe0`.

The local Git OAuth credential lacked the `workflow` scope, so GitHub rejected
the initial ref update after accepting the objects. The authorized connected
GitHub integration published the branch at that **same exact commit SHA**. No
commit was replaced or rewritten and no force update was used. The local branch
tracks `origin/migration/datn-monorepo`. A documentation follow-up records this
publication. [Server CI run 43910187280](https://github.com/ng-gbao/DATN-Server/actions/runs/43910187280)
completed successfully on the restructuring commit: 64 tests passed in 58.03
seconds, 200 unique synthetic messages became 200 actual Influx points, backlog
drained, and the measured artifact was uploaded (170.19 confirmed unique
messages/second for that bounded CI run). This does not measure sustained
capacity. The documentation-only follow-up triggers the same workflow again;
current branch results are available in the PR checks.
The final branch reference above resolves the documentation-inclusive tip; a
commit cannot embed its own SHA inside its tracked report.

## Rollback procedure (preserve latest state)

1. Stop mock publishers. Take **new** native Influx/SQLite and cold volume backups
   before rollback; the initial backup predates the added regression telemetry.
   Do not restore the initial data snapshot over live volumes or Gateway state.
2. Stop only `simugw-processing` first. Inspect/preserve its pending outbox with
   SQLite's backup API. Leave `.local/state/` and all secret files intact.
3. For source/config rollback, extract selected backed-up files to a protected
   temporary directory, inspect them, and copy only required source/config files
   into the current component paths. Keep runtime/data/credentials. Retain the
   current correct workspace paths in installed units and broker configuration;
   restoring the old absolute paths verbatim would make services fail.
4. For Docker rollback, keep project `datn-server` and the exact recorded eight
   volume identities. Keep relative bind sources under the current Server root.
   Recreate only affected containers using the retained original image; never
   remove/recreate volumes or initialize databases. Compare telemetry/inbox
   baseline again, verify setup exit 0, four healthy services and Grafana queries.
5. If undoing the Git-root relocation itself is necessary, first bundle/archive
   **all current refs and metadata** outside the workspace, including migration
   commits. Stop writes to Git. Preserve root `.git` in that protected backup,
   then restore the original `Server/.git` from `workspace-before.tar.gz` into an
   empty metadata location. Recover the original tracked workflow path from the
   archive. Leave all application data in place. The original HEAD is the SHA
   above; `git bundle verify server-history.bundle` validates history recovery.
   Keep migration source/reports outside the restored index as needed; do not
   run `git clean`, reset, or force push. This restores the original local Git
   layout while retaining a recoverable copy of all later commits.
6. Reload user systemd and start the three project services. Verify current
   process cwd/profile, both MQTT connections, outbox integrity/pending rows,
   actual Influx persistence and Grafana before resuming publishers.

The preferred rollback retains the corrected directories/mounts and current
persistent data. Returning physically to old directories would require a separate
coordinated unit/bind-mount migration and fresh backups.

## Remaining work and repository rename

No local data/runtime blocker remains. Pi/ESP32 deployment is outside this
migration. The private remote name deliberately remains DATN-Server until PR
review/merge. Review and merge the PR without rewriting existing ancestry; do not
merge automatically.

After review, successful CI and merge:

1. In GitHub, open `ng-gbao/DATN-Server` → Settings → General → Repository name,
   enter `DATN` and rename. Keep **private** visibility; do not create a second
   repository or delete the existing one.
2. Alternatively, after explicitly authorizing the rename in that later session:
   `gh repo rename DATN --repo ng-gbao/DATN-Server --yes`.
3. Update this checkout and other clones:

   ```sh
   cd /home/shazy/DATN
   git remote set-url origin https://github.com/ng-gbao/DATN.git
   git fetch origin
   git remote -v
   gh repo view ng-gbao/DATN --json nameWithOwner,isPrivate,defaultBranchRef
   ```

4. Confirm private visibility, default `main`, preserved history/PRs and CI.
   Update clone URLs and external references. Root location, Compose project
   name `datn-server`, existing volumes, credentials and Gateway profile stay
   independent of the GitHub repository name.
