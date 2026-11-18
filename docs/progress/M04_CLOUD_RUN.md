# M04 cloud campaign

## Preflight

- Repository: ng-gbao/DATN; fresh isolated checkout /workspace/DATN.
- Main baseline: 64d6bca8f88b685b5256f27d9aea16f3558fbb8a.
- PR #9 and PR #10 verified merged live; #10 head is exactly ad8ef660c4dafd5c3bca5ffcf06c4958aba85aad and is an ancestor of main.
- Branch: feat/m04-cloud-to-hardware; no stacked dependency remains.
- Approved contract, registry, compatibility, handoff, implementation report and Gateway instructions/SRS read.
- Existing /workspace/DATN-Server checkout, credentials, ignored state and running containers remain untouched.
- The pre-existing untracked audit report is not present in this fresh clone. No audit file was removed or modified; the handoff's historical hash is not claimed as a new verification.
- Hardware deployment, network changes, credential regeneration and Docker-volume deletion are prohibited. Disposable test volumes will be retained, not deleted.

## Verified checkpoints

### 04.3 — PASS (software; physical connectivity pending)
- Implementation: cbff84c plus corrected pinned-IDF5 adapter 813f83c4b651de0fadcf4f63fac4150543713b4f.
- Twelve portable telemetry scenarios + all 30 existing INA219 host cases PASS.
- Node CI https://github.com/ng-gbao/DATN/actions/runs/44163891099 PASS: USB and OTA, 1084115 / 1966080 flash bytes; 42240 / 327680 static RAM bytes. Firmware artifact uploaded.
- Pinned platform 8.0.0 resolved Arduino 3.3.12/IDF5; first IDF4-style config failed and was repaired. Local PlatformIO package registry is blocked (403); real firmware builds were executed in GitHub CI, not claimed locally.
- Baseline Gateway official isolated suite: 212 PASS / 2 installed-systemd deselected (81.60s); Server unit baseline 131 PASS. Direct Gateway invocation before private test provisioning was invalid; official runner supersedes it.
- Security and both backend workflows passed for 813f83c.

## Current milestone

**04.7 — PASS (software release qualification). Overall software campaign: PASS.**

Qualified implementation commit: `d067c32d53700166a8b13bc4e2e0f8f2465f94eb`.
Live GitHub evidence was checked on 2026-11-18; all four workflows completed
successfully for that exact PR head. This closeout changes reports only; it does
not repeat completed milestones or alter runtime code, firmware or deployment.

Current phase: final report verification and review handoff. Keep PR #11 in draft
until the documentation-only closeout head has green checks, then mark it ready.
Next action after that gate: technical review of PR #11, followed only by a
separately authorized Server-first hardware rollout using the prepared checklist.
No merge or deployment is authorized by this handoff.

Known unresolved software defects/release blockers: none identified by the
executed acceptance checks. Physical MQTT/UTC/radio, privileged firewall and
installed-systemd acceptance remain NOT EXECUTED; local PlatformIO compilation
remains unavailable because its registry is blocked, with USB/OTA builds verified
in GitHub CI instead. Branch-protection administration is unavailable (403), so
no unverified check-skipping policy was introduced. The absent audit report in
this fresh clone cannot be hash-reverified; no existing audit file was modified.

**Cloud-verified software release candidate. Physical deployment pending.**
Milestones 04.8 and 05.0 remain outside scope.

### 04.4 — PASS (isolated transport)
- Gateway callback → bounded queue → Processor preserves QoS/retain; invalid flags reject before durable insertion without claiming UUIDs.
- New local/mock broker templates prohibit retained publishes. Existing live configuration untouched.
- Unit slice185 PASS; full official isolated runner220 PASS, 2 installed-systemd deselected, 88.28s.
- Live retained attempts, fresh subscriptions, legacy retained-store delivery, QoS0 rejection/same-ID QoS1 acceptance independently verified.
- Auth/ACL/TLS, replay/outbox capacity/atomicity/crash windows and retry regression included.
- Test collection initially found duplicate module basenames; unique transport-admission test filename fixed collection. No assertion removed.

### 04.5 — PASS (deployment preparation only)
- Fourteen public templates: persistent AP creation, NetworkManager handoff, same-radio channel policy, hostapd, DHCP-only dnsmasq, synchronized-only chrony, segmented Node WLAN, authenticated AP/loopback broker, Gateway profile and least-privilege service units.
- Preparation writes only a new directory, rejects existing/symlinked destinations; no credentials generated. Read-only inspection records OBSERVED/UNVERIFIED/UNAVAILABLE, never fabricates readiness.
- Fifteen repository/tool tests PASS, including no-overwrite/symlink behavior and shell syntax; contract generators/links PASS. Preparation and read-only Cloud inspection executed successfully.
- Server-first rollout, VMware8884→TLS8883 mapping, CA/SAN verification, health, rollback, channel/interface recovery and time failure procedures documented in deploy/m04/README.md.
- Physical AP/STA, DHCP, chrony service, nftables, service installation/startup and VMware/Pi deployment NOT EXECUTED and remain hardware acceptance items.

### 04.6 — PASS (actual isolated complete pipeline)
- Full Server verifier with --m04:161 PASS in161.95s, including all131 unit and30 integration cases.
- Real local authenticated broker→actual Gateway (separately locked venv)→verified upstream TLS→consumer→Influx→Grafana.
- All six functional profiles, all required negative categories, storage numeric types/tags/source times, same-time distinct IDs, upstream outage, Gateway SIGKILL/restart, exact outbox bytes, replay and Server dedup verified.
- Device-selectable additive dashboard covers Core, calibrated/raw temperatures, availability/status/sample-age and peripheral-rail monitoring; both device selections query successfully. Legacy dashboard unchanged.
- Bounded Server workload200 stored /20 duplicates /20 rejects /0 pending, healthy,139.0 confirmed unique messages/s over1.439s (synthetic Cloud burst only).
- First Grafana startup permission failure repaired by normalizing public assets only. No real credential/runtime state copied; all test volumes retained. Environment resume did not erase verified log evidence.
- Details and exact command: docs/progress/M04_INTEGRATION.md.

### 04.7 — PASS (release evidence verified)
- Fast gate PASS:18 repository/tool tests,42 Node host scenarios,185 Gateway unit tests,131 Server unit tests, target contract, generated runtime/Node/dashboard consistency, lint and194 links.
- Full local history and staged security scans/self-tests PASS; GitHub repeats full-history scanning and synthetic detection.
- Safe public PlatformIO dependency cache and Node pip cache added; Server pip cache includes Gateway lock. No private header/compiled-object cache. Security obsolete runs cancel safely; independent workflows remain concurrent.
- Branch protection/rulesets403: administrative policy unavailable. No new path skipping; Node workflow always reports its existing named check. No cache speedup is inferred from a cold-cache run.
- Browser logged in/rendered additive M04 dashboard:18 visible queries,0 errors. Actual all-panel API coverage already passed for both devices.
- Final release instructions, exact commands, checkpoint/file inventory, roll-forward/rollback and hardware checklist: docs/progress/M04_RELEASE.md.

## Final GitHub evidence for d067c32

| Workflow | Live result | Executed evidence |
| --- | --- | --- |
| [Node CI](https://github.com/ng-gbao/DATN/actions/runs/44169353242) | PASS | USB and OTA builds, 42 host scenarios, registry check, firmware digests/resolved toolchain and artifact upload |
| [Gateway CI](https://github.com/ng-gbao/DATN/actions/runs/44169353479) | PASS | 220 passed, 2 installed-systemd tests deliberately deselected; 84.83s; synthetic reports uploaded |
| [Server CI](https://github.com/ng-gbao/DATN/actions/runs/44169353666) | PASS | 131 unit tests, then 161 complete-stack cases including 30 live integration tests; 85.57s; bounded workload/artifact passed |
| [Repository Security](https://github.com/ng-gbao/DATN/actions/runs/44169353524) | PASS | 231 tracked paths/history clean, pinned Gitleaks 8.30.1 synthetic detection, 18 repository/tool checks and 194 internal links |

Both firmware images use 1,084,115 of 1,966,080 application bytes and 42,240 of
327,680 static RAM bytes. The Node dependency cache was a **miss** on this run and
was saved successfully; observed build durations were USB 176.06s and OTA 52.36s.
These cold-run observations do not establish a cache speedup.

The CI bounded Server workload verified 200 unique stored points, 20 duplicate
deliveries, 20 invalid rejections, zero workload backlog and a healthy consumer.
It measured 154.05 confirmed unique messages/s over 1.298s, including CLI/poll
overhead; this is a short synthetic Server burst, not Gateway/Pi capacity.

Artifact metadata was checked against the qualified head; all were present and
unexpired at verification:

- `node-firmware`: artifact 14366323292, including USB/OTA binaries, SHA256SUMS
  and resolved-package evidence.
- `gateway-test-reports`: artifact 14366432737, JUnit and synthetic stress reports.
- `synthetic-load-result`: artifact 14366622595, bounded workload JSON.

Final diff review confirmed the approved registry/schema/fixtures, Gateway outbox
implementation, Server runtime/storage, Node acquisition/OTA/OLED implementations
and partition table remain unchanged from the campaign baseline. Existing runtime,
credentials and ignored files were preserved. No physical deployment, database
reset, Docker-volume deletion, branch-protection change or PR merge was performed.

Review PR: https://github.com/ng-gbao/DATN/pull/11, targeting main. The live PR head
and checks are authoritative for the subsequent documentation-only closeout.
If interrupted before review handoff, inspect that head's checks and draft state;
resume here without rerunning or reimplementing completed milestones.
