# M04.8–M04.9 Cloud campaign checkpoint

Repository:ng-gbao/DATN. Branch:feat/m04-deployment-readiness.
Base:95646bb09973e96307ea9439050708fc62992260 (verified live PR #11 head).
PR #11 remains open/unmerged and unchanged; the new PR depends on it and targets
main to run existing CI. Never merge either PR automatically.

## Current step

M04.8 local software qualification complete and pushed as
e8ec332e85c6440602285d9ea6427b4733edf747. M04.9 tooling/runbook and39 fixture tests
are implemented/locally verified; final PASS awaits all four exact-head workflows,
release metadata and firmware artifact verification. PR:[#12](https://github.com/ng-gbao/DATN/pull/12), draft pending those gates.
Current commit is identified by repository history (`git log -1 --format='%H %s'`);
never hardcode a prior SHA as release head.

Completed: isolated service replacement/full shutdown/restart/data preservation;
Gateway config/command-fixture tests; startup/UTC/guard ordering; read-only
Server/Gateway/Node/end-to-end acceptance foundation. See
[actual rehearsal evidence](M04_8_REHEARSAL.md).

Actual checks:220 Gateway PASS/2 installed-systemd deselected;161 previous Server
cases PASS plus repaired operational case1 PASS (62.33s);42 Node host cases PASS;
25 M04.8 repository tests PASS (39 including M04.9 tool fixtures); lint,
contract/generators/links PASS. Initial failures and root-cause fixes are recorded
in the rehearsal report; final CI will run the complete162-case Server suite.

M04.9 deliverables: gated no-overwrite installation and activation, actual-source/
firmware/image inventory, sanitized acceptance checks and practical M05 runbook.
See [handoff](M04_9_HANDOFF.md) for files, tests and physical limitations.

Remaining: commit/push the verified M04.9 package, verify full exact-head CI and
artifact provenance/checksums; review diff/security, update PR/handoff and final
status. Local PlatformIO
registry remains blocked; real USB/OTA builds run in Node CI, never claimed local.

Next action: generate release metadata after committing a clean source, then inspect all four
GitHub workflows and artifacts. Do not repeat M04.3–04.7 or perform M05 deployment.

Durable state/volumes, installed services, credentials, physical network and PR #11
are preserved. Cloud tests mutate only owned temporary fixtures/projects. No
physical/reboot/firewall acceptance is claimed. Resume from this file and commits.
