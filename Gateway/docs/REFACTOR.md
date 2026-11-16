# Structural refactor report

The gateway and all 50 original tests are verified in the new layout. No business
logic, schema rules, ACL permissions, TLS settings, MQTT behavior, dependency
versions or application source files were changed. Test assertions are unchanged;
only mock imports and generated-artifact paths were relocated.

## Previous and current layout

| Previous location | Current location |
|---|---|
| src/gateway/, tests/unit/, tests/integration/, tests/stress/ | Kept in place |
| mock/ | scripts/node.py, scripts/receiver.py, scripts/__init__.py |
| config/, schemas/, mosquitto/, systemd/ | config/ (authored config) and .local/systemd/ (generated VM units) |
| IoT_Gateway_Codex_Spec_v1/ | Root AGENTS.md, docs/SRS.md with annexes, config/, tests/fixtures/ |
| Root implementation/deployment docs, authored final report | docs/ |
| runtime/, state/, logs/, reports/, downloads/ | .local/ under the same child names |
| .pytest_cache/, source/test/mock __pycache__/ | .local/cache/ |
| .venv/, .tools/ | Kept in place, existing files byte-identical |

Root now contains README.md, AGENTS.md, pyproject.toml, requirements.lock and
.gitignore, plus src/, config/, scripts/, tests/, docs/, .local/, .venv/, .tools/.
Grouped tests keep their meaningful unit/integration/stress boundaries.
Original environment/tool caches remain inside their untouched dependency trees;
new project Python, pytest and uv caches use .local/cache/. Isolated test runtime
goes into timestamped .local/test-runs/ directories.

## Moves

The following records include cache directory moves, so no historical bytecode
was silently discarded. Full machine-readable inventory: ../.local/refactor/moves.json.

| Old path | New path |
|---|---|
| `runtime` | `.local/runtime` |
| `state` | `.local/state` |
| `logs` | `.local/logs` |
| `reports` | `.local/reports` |
| `downloads` | `.local/downloads` |
| `.local/reports/final-report.md` | `docs/IMPLEMENTATION_REPORT.md` |
| `.pytest_cache` | `.local/cache/pytest` |
| `mock/__pycache__` | `.local/cache/legacy-bytecode/mock/__pycache__` |
| `tests/__pycache__` | `.local/cache/legacy-bytecode/tests/__pycache__` |
| `tests/integration/__pycache__` | `.local/cache/legacy-bytecode/tests/integration/__pycache__` |
| `tests/unit/__pycache__` | `.local/cache/legacy-bytecode/tests/unit/__pycache__` |
| `tests/stress/__pycache__` | `.local/cache/legacy-bytecode/tests/stress/__pycache__` |
| `src/gateway/__pycache__` | `.local/cache/legacy-bytecode/src/gateway/__pycache__` |
| `mock/node.py` | `scripts/node.py` |
| `mock/receiver.py` | `scripts/receiver.py` |
| `mock/__init__.py` | `scripts/__init__.py` |
| `mosquitto/local.acl` | `config/local.acl` |
| `mosquitto/server.acl` | `config/server.acl` |
| `schemas/node_data.schema.json` | `config/node_data.schema.json` |
| `systemd/simugw-pi.service` | `config/simugw-pi.service` |
| `systemd/simugw-processing.service` | `.local/systemd/simugw-processing.service` |
| `systemd/simugw-local.service` | `.local/systemd/simugw-local.service` |
| `systemd/simugw-server.service` | `.local/systemd/simugw-server.service` |
| `IMPLEMENTATION.md` | `docs/IMPLEMENTATION.md` |
| `DEPLOY_PI.md` | `docs/DEPLOY_PI.md` |
| `IoT_Gateway_Codex_Spec_v1/AGENTS.md` | `AGENTS.md` |
| `IoT_Gateway_Codex_Spec_v1/SRS.md` | `docs/SRS.md` |
| `IoT_Gateway_Codex_Spec_v1/fixtures/node_02.schema_valid.json` | `tests/fixtures/node_02.schema_valid.json` |
| `IoT_Gateway_Codex_Spec_v1/fixtures/node_01.schema_valid.json` | `tests/fixtures/node_01.schema_valid.json` |

Historical reports were additionally copied byte-for-byte to
.local/history/pre-refactor/ before any current report was regenerated.
The original full-project inventory is stored outside the project in the backup.

## Merged and removed redundant files

- `IoT_Gateway_Codex_Spec_v1/CODEX_TASK.md`: Full content merged into docs/SRS.md annex.
- `IoT_Gateway_Codex_Spec_v1/README.md`: Full content merged into docs/SRS.md annex.
- `IoT_Gateway_Codex_Spec_v1/schemas/node_data.schema.json`: Byte-identical copy of config/node_data.schema.json.
- `IoT_Gateway_Codex_Spec_v1/config/reference.toml`: Same common config except original CA path; provenance retained in docs/IMPLEMENTATION.md.
- `scripts/report.sh`: Redundant wrapper; invoke existing scripts/report.py directly.

Empty source directories were removed after moving their files. No unique source,
credentials, certificates, replay data or historical evidence was deleted.
The SRS's technical requirements were preserved; only path references changed.
Both original specification README and execution task survive in SRS annexes.
The old reference config's distinct CA path (certs/mock_ca.crt) remains documented
in IMPLEMENTATION.md. config/common.toml is now the single defaults file.

## Updated commands and service definitions

Run from the project root:

```bash
export PYTHONPYCACHEPREFIX="$PWD/.local/cache/python"
bash scripts/bootstrap.sh
.venv/bin/python scripts/install-user-services.py
systemctl --user daemon-reload
systemctl --user restart simugw-local simugw-server simugw-processing
bash scripts/test.sh
PYTHONPATH=src .venv/bin/python -m scripts.receiver
# Separate terminal, with the same cache export:
PYTHONPATH=src .venv/bin/python -m scripts.node --device node_01 --seed 42 --count 10 --rate 1
.venv/bin/python scripts/report.py
```

Use new seeds when repeating mocks within the replay window.
The normal gateway command remains bash scripts/run.sh (or its existing systemd unit).
The broker launcher now loads .local/runtime/{local,server}.conf; these reference
config/{local,server}.acl and the preserved password/certificate files.
Generated VM unit copies live in .local/systemd/; installed user-unit names and
launcher paths are unchanged. The installer still refuses differing unrelated
unit content. Pi's authored system-level template is config/simugw-pi.service.

| User service | Final state | Startup |
|---|---|---|
| simugw-local | active | enabled |
| simugw-server | active | enabled |
| simugw-processing | active | enabled |

Both brokers were restarted and verified at 127.0.0.1:1883 and TLS :8883.
No host OS, system Python, router, external server or unrelated service was changed.

## Executed validation and regression diagnosis

- All project Python parsed; gateway and relocated mock imports succeeded.
- VM/Pi config loading and canonical schema paths validated; VM CA, replay DB,
  broker ACL, password and key/certificate references resolve to existing files.
- All gateway source and existing .venv/.tools files matched their backup hashes.
- Credentials, certificates and password/env files remained byte-identical.
- Service shutdown released SQLite; explicit WAL checkpoint returned [0,0,0],
  integrity_check returned ok. Before moving, after moving and after service
  restart, all six replay rows and their logical checksum matched. New smoke data
  subsequently undergoes normal TTL cleanup; original state remains in the backup.
- Original report files match their archived historical copies byte-for-byte.
- Shell syntax and user-unit validation completed. systemd-analyze reported the
  pre-existing unrelated spice-vdagent Install/StandardError warning; it was untouched.
- First full run: 4 PASS, 46 setup ERROR. The relocated pytest --basetemp parent
  did not exist; pytest creates the final directory but requires its parent.
  Added mkdir -p .local/test-runs .local/reports in the runner. Assertions and
  application behavior were not changed. Failure evidence is retained in
  .local/refactor/initial-path-failure.xml and .log.
- Unit retest: 26 PASS, in .local/refactor/unit-retest.xml/.log.
- Full regression: **50 PASS, 0 FAIL, 0 SKIP in 50.19 seconds**.
  AT-01 through AT-25 PASS, including real broker ACL/TLS/outage/replay/restart
  and three stress rates. pip check found no broken requirements.
- Standalone relocated mock CLIs: **6/6 messages received and confirmed**, three
  per device, with metadata and duplicate checks, through the installed service.
- Final audit found no mock credential values in authored docs or report evidence.
  .local/ and runtime files retain restrictive permissions; no new __pycache__
  directories appeared under src/, scripts/ or tests/.

Evidence: [acceptance matrix](../.local/reports/test-results.md),
[JUnit](../.local/reports/all-tests.xml), [full test log](../.local/reports/all-tests.log),
[CLI smoke](../.local/reports/cli-smoke.json),
[preservation checks](../.local/refactor/preservation.json),
[post-restart replay check](../.local/refactor/replay-after-service-restart.json),
[unchanged contracts](../.local/refactor/unchanged-contracts.json) and
[final audit](../.local/refactor/final-audit.json).

## Backup and rollback

Protected backup outside the project root:

```text
/home/shazy/DATN_VMware/SimuGW-backup-20261109T183339Z
```

The 0700 backup directory contains project.tar.gz (complete stopped project,
including .venv/.tools), a verified SHA256, full inventory with modes/hashes,
SQLite checks and the three original project user-unit files. Treat it as sensitive:
it contains private runtime files. Never commit, publish or paste its contents.

Rollback is prepared but **not executed**, because validation passed:

```bash
bash /home/shazy/DATN_VMware/SimuGW-backup-20261109T183339Z/rollback.sh --restore
```

The script verifies the archive checksum, stops only SimuGW services, saves the
refactored tree as a sibling directory, restores the old project at its original
absolute path (including the original venv), restores only the three saved user
units, reloads systemd and starts them. It preserves the refactored tree for
diagnosis, so rollback does not discard data generated since the backup.
A later rollback can restore older replay history; review fresh accepted IDs first.

## Remaining issues

No unresolved structural regressions. Existing limitations remain: no physical Pi
or reboot validation, user-manager startup depends on login/administrator-managed
linger, QoS 1 can duplicate, and the MVP has no durable outbox. See DEPLOY_PI.md
and IMPLEMENTATION.md. Old paths embedded inside archived raw evidence are
intentionally preserved historical records, not active configuration.
