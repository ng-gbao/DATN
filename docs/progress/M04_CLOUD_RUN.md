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

## Current milestone

04.3 — IN PROGRESS. Phase: firmware publisher and host verification.

Last verified commit: baseline 64d6bca8f88b685b5256f27d9aea16f3558fbb8a (ancestry/source inspection only).

Tests executed: portable Node host suite (12 telemetry scenarios + 30 existing INA219 cases) and registry drift checks PASS.
Tests not executed: USB/OTA firmware builds pending GitHub CI; local PlatformIO package retrieval blocked by network 403. Backend suites, end-to-end and release CI remain pending.
Known defects: first Node CI exposed the pinned platform 8.0.0 uses Arduino 3.3.12/IDF5 nested MQTT configuration, not IDF4. The adapter is corrected; both firmware rebuilds are pending. Baseline Gateway still discards QoS/retain metadata and local retain prohibition is missing.
Remaining: 04.3–04.7 in order; each requires identifiable verified checkpoint.
Next exact action: implement bounded ESP-IDF MQTT QoS1 publisher and portable snapshot/queue tests, then build USB and OTA.

Final target: **Cloud-verified software release candidate. Physical deployment pending.**
04.8 and 05.0 are not in scope.

04.3 verification: Server baseline 131 unit tests PASS; Gateway official isolated baseline 180 unit tests PASS after installing pip into its dedicated venv. The first direct Gateway run without provisioned test CA was an invalid harness invocation and is superseded by the official isolated runner.
