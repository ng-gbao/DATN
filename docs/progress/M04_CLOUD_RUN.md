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
04.4 — implementation/tests verified locally; preparing milestone commit.
Current phase: checkpoint transport admission/broker policy.
Last verified code commit: 813f83c4b651de0fadcf4f63fac4150543713b4f.
Next exact action: commit verified 04.4 changes, qualify 04.5 preparation, then build isolated full pipeline for 04.6.
Not executed: physical MQTT/UTC/radio tests, hardware deployment, final release CI.
Known unresolved software defects: none in verified 04.3.
Remaining: 04.4 checkpoint, 04.5–04.7.

Final target: **Cloud-verified software release candidate. Physical deployment pending.**
04.8 and 05.0 are not in scope.
