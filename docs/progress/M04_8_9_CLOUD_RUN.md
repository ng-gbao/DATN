# M04.8–M04.9 Cloud campaign checkpoint

Repository:ng-gbao/DATN. Branch:feat/m04-deployment-readiness.
Base:95646bb09973e96307ea9439050708fc62992260 (verified live PR #11 head).
PR #11 remains open/unmerged and unchanged; the new PR depends on it and targets
main to run existing CI. Never merge either PR automatically.

## Current step

**M04.8–M04.9: Cloud-verified deployment readiness. PASS.**
**M05.0: Physical hardware deployment pending.**

M04.8 checkpoint:e8ec332e85c6440602285d9ea6427b4733edf747.
Qualified combined implementation:d00582f361c830fd365345631c19ab06d75b04b8.
All four exact-head workflows, their steps and expected artifact metadata were
verified live on2026-11-18. PR:[#12](https://github.com/ng-gbao/DATN/pull/12).
The final closeout changes reports only; verify its four workflows before marking
the PR ready. Source/release manifests always derive HEAD dynamically.

Completed: isolated service replacement/full shutdown/restart/data preservation;
Gateway config/command-fixture tests; startup/UTC/guard ordering; read-only
Server/Gateway/Node/end-to-end acceptance foundation. See
[actual rehearsal evidence](M04_8_REHEARSAL.md).

Actual checks:220 Gateway PASS/2 installed-systemd deselected;161 previous Server
cases PASS plus repaired operational case1 PASS (62.33s);42 Node host cases PASS;
25 M04.8 repository tests PASS (39 including M04.9 tool fixtures); lint,
contract/generators/links PASS. Final CI passed the complete162-case Server suite
together. Initial failures and root-cause fixes are recorded in the rehearsal report.

M04.9 deliverables: gated no-overwrite installation and activation, actual-source/
firmware/image inventory, sanitized acceptance checks and practical M05 runbook.
See [handoff](M04_9_HANDOFF.md) for files, tests and physical limitations.

No unresolved software blocker remains in executed acceptance. Next action:
verify the report-only closeout head, mark PR #12 ready, then technical review of
the dependent PRs. Never merge automatically or start M05. Do not repeat completed
milestones. If interrupted, inspect live PR head/checks/draft state and resume here.

## Final combined CI evidence

| Workflow | Qualified d00582f evidence |
| --- | --- |
| [Node CI](https://github.com/ng-gbao/DATN/actions/runs/44282245032) | PASS: fresh USB/OTA,42 host cases, registry, firmware checksum/size/source manifest, artifact upload |
| [Gateway CI](https://github.com/ng-gbao/DATN/actions/runs/44282244877) | PASS:220 tests,2 installed-systemd deselected,85.97s; synthetic reports |
| [Server CI](https://github.com/ng-gbao/DATN/actions/runs/44282244949) | PASS:131 unit then162 complete cases including31 integration,123.44s; lifecycle, full pipeline, backup/restore/load |
| [Repository Security](https://github.com/ng-gbao/DATN/actions/runs/44282245006) | PASS:246 tracked paths/full history, Gitleaks8.30.1 self-test,39 repository tests,209 internal links |

Both firmware images:1,084,115/1,966,080 flash bytes and42,240/327,680 RAM;
USB163.62s, OTA66.50s, cold public dependency cache. CI executes the real release
tool against the actual checkout SHA and actual binaries before publishing
release.json/SHA256SUMS/resolved packages. No local firmware compilation is claimed.

Bounded Server burst:200 unique points across2 devices,20 duplicate deliveries,
20 invalid rejections,0 pending, healthy consumer; storage1.274s/157.04 unique/s
including CLI/polling overhead. Not sustained capacity or physical Pi performance.

Unexpired artifacts tied to the qualified head:node-firmware14417986619
(ZIP SHA256:6dbe371d3af2d50faf65088509105352bb33fd4fa736fad81801ba013682b69d),
gateway-test-reports14416069744, synthetic-load-result14418330536.
The connector returned a firmware download reference; Cloud's separate file-host
tunnel denied local re-download403. Local extraction/re-hashing is NOT claimed;
actual binary checksum/size/source verification passed inside Node CI. Operator
retrieval and independent verification commands are in the M05 runbook.

The original CI fixture used host chrony accidentally; security CI exposed it.
d00582f mocks missing host observations, preserving assertions. All39 tests then
passed in CI. Earlier superseded Node runs were canceled by configured concurrency;
the qualified combined run completed successfully. No mandatory gate was removed.

Actual-source inventory generated locally with a real isolated Server image ID;
contract/registry/schema/fixtures, Node runtime/partitions, Gateway runtime/outbox
and Server runtime/storage diff unchanged from95646bb. Worktree/secret-path review
and staged/full-history security passed. PR #11 remains unchanged and unmerged.

Durable state/volumes, installed services, credentials, physical network and PR #11
are preserved. Cloud tests mutate only owned temporary fixtures/projects. No
physical/reboot/firewall acceptance is claimed. Resume from this file and commits.
Local PlatformIO access and local artifact re-download are unavailable; neither
was bypassed. Physical AP/STA/DHCP/NTP/VMware/nft/systemd/reboot/sensor/OTA checks
remain NOT EXECUTED and are the separately authorized M05 operator work.
