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
04.7 — CI optimization and release qualification.
Current phase: safe dependency caches, final complete regression and CI evidence.
Last verified code commit: 2ca88f2583cb3df922f8be28ebc32089eae41282 (M04.6).
Next exact action: push the 04.7 release-gate checkpoint, inspect all four CI results, repair failures, record final qualification and mark PR ready only after green.
Not executed: physical MQTT/UTC/radio tests, hardware deployment, final release CI.
Known unresolved software defects: none in verified 04.3.
Remaining: 04.7 complete release gate and final CI; hardware deployment remains pending.

Final target: **Cloud-verified software release candidate. Physical deployment pending.**
04.8 and 05.0 are not in scope.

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

### 04.7 — IN PROGRESS (release CI pending)
- Fast gate PASS:18 repository/tool tests,42 Node host scenarios,185 Gateway unit tests,131 Server unit tests, target contract, generated runtime/Node/dashboard consistency, lint and194 links.
- Full local history security scan/self-test PASS; staged scan required before release commit.
- Safe public PlatformIO dependency cache and Node pip cache added; Server pip cache includes Gateway lock. No private header/compiled-object cache. Security obsolete runs cancel safely; independent workflows remain concurrent.
- Branch protection/rulesets403: administrative policy unavailable. No new path skipping; Node workflow always reports its existing named check. No speedup claimed yet.
- Browser logged in/rendered additive M04 dashboard:18 visible queries,0 errors. Actual all-panel API coverage already passed for both devices.
- Final release instructions, exact commands, checkpoint/file inventory, roll-forward/rollback and hardware checklist: docs/progress/M04_RELEASE.md.
