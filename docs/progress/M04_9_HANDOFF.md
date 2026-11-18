# M04.9 physical deployment handoff

**M04.8–M04.9: Cloud-verified deployment readiness. PASS.**
**M05.0: Physical hardware deployment pending.**

Qualified implementation:d00582f361c830fd365345631c19ab06d75b04b8, all four
workflows PASS. The [campaign checkpoint](M04_8_9_CLOUD_RUN.md) records exact CI
links, counts, artifact identities, fixes and limitations. A report-only closeout
must retain green checks before review readiness. Physical deployment is NOT STARTED.

## Deliverable package

- [Operator runbook](../deployment/M05_HARDWARE_ROLLOUT.md): Server-first VMware
  inspection/map8884→TLS8883, private backup, upgrade/startup/smoke, rollback;
  Pi ownership/AP/channel/DHCP/UTC/broker/TLS/segmentation/systemd; ESP32 private
  build/identity/USB/OTA/recovery; real end-to-end/reboot acceptance and evidence.
- [Public preparation](../../deploy/m04/prepare.py) and
  [configuration validator](../../deploy/m04/validate.py), with16 public templates.
- [No-overwrite installer](../../deploy/m04/install.py): read-only plan by default;
  reviewed plan SHA + explicit operator authorization required to write new public
  files. Existing differing files/symlinks/unresolved settings are refused. No
  service/network/firewall/credential/database command is executed by installation.
- [Gated activation](../../deploy/m04/activate.py): plan by default; M05-only
  authorization, private configuration/backup review and local recovery flags
  required. Refuses active legacy owners. Never disconnects STA, resets state,
  flushes firewall or reboots. Cloud tests use mocked commands only.
- [Read-only acceptance CLI](../../deploy/m04/acceptance.py) and
  [private configuration example](../../deploy/m04/acceptance.example.toml): independently
  select server/gateway/node/e2e; sanitized human/JSON results, no synthetic publish.
  Real observed device/UUID/source time selects storage/query evidence. TLS chain/
  hostname, MQTT authentication, readiness, typed event-time storage and Grafana
  query were verified against the actual isolated stack.
- [Release inventory](../../deploy/m04/release.py): actual clean source/tree,
  contract/template hashes, versions/service image pins, CI lookup and dependencies;
  optional observed Docker image ID/digests and firmware checksums/partition bounds.
  Missing artifact/image evidence remains UNVERIFIED. No old SHA is a release head.
  Node CI validates exact source/artifact provenance and uploads release.json with
  USB/OTA binaries, SHA256SUMS and resolved packages. Private firmware remains local.

## Actual local tests and limitations

39 repository/tool tests PASS, including healthy/missing service, wrong port,
invalid certificate trust, MQTT authentication refusal, unavailable broker,
permission denial, unsynchronized NTP, missing AP, wrong ownership/subnet/channel,
conflicts, malformed output, private Compose-secret permissions, partial end-to-end
visibility, wrong numeric storage type, missing/wrong-checksum artifacts and gated
plan/install/activation behavior. Fixture state survives installation/conflict;
read-only checks issue no mutation commands. Activation's approved path is tested
only with mocks, never against Cloud systemd.

M04.8 component evidence:220 Gateway PASS/2 installed-systemd deselected,42 Node
host scenarios,161 previous Server tests plus repaired operational test PASS;
all11 live Server/e2e operator probes PASS, lint/contract/generators/links PASS.
Final complete CI passed all162 Server cases together and real USB/OTA builds.
Local PlatformIO registry is blocked; no local firmware compilation is claimed.

Unavailable in Cloud: physical radio/regulatory/channel combinations, actual Pi
DHCP/NTP, privileged nft packet flow, installed units/reboot, VMware reachability,
physical calibration/scheduling/OTA. /stats does not expose MQTT/time/binary digest;
those checks honestly remain UNVERIFIED until independently observed. Cross-host
log/Compose access is not invented. CLI exit2 indicates partial visibility.

No physical deployment, active host networking, installed service, real secret,
historical database or previous report was changed. All disposable volumes were
retained. No registry/contract/fixture, Node runtime, Gateway runtime/outbox or
Server runtime/storage modification was needed. The Gateway quota test alone now
uses a deterministic clock; all original behavior assertions remain.

The new PR depends on open PR #11 and includes its changes while targeting main.
Neither PR may be auto-merged. Final CI links and continuation are in
[campaign checkpoint](M04_8_9_CLOUD_RUN.md).
