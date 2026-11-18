# M04.8 deployment rehearsal

**M04.8: PASS (Cloud software rehearsal).** Final combined CI at
d00582f361c830fd365345631c19ab06d75b04b8 passed all162 Server cases together,
220 Gateway cases,42 Node host cases, USB/OTA builds and security/tool checks.
Exact links are in the [campaign checkpoint](M04_8_9_CLOUD_RUN.md).

Software rehearsal qualified on 2026-11-18 in managed Debian13 x86-64 Cloud;
physical Pi/Ubuntu VMware/ESP32 deployment is not claimed. PR #11 remains unchanged
at95646bb; this branch depends on it while it remains unmerged.

## Executed qualification

```sh
python3.13 -B -m unittest discover -s tools -p 'test_*.py'
python3.13 -B -m deploy.m04.validate
Server/.venv/bin/python -m ruff check Server/server Server/scripts Server/tests
python3.13 Node/test/run_host.py
LD_LIBRARY_PATH="$PWD/Gateway/.tools/mosquitto/usr/lib/x86_64-linux-gnu" \
  Gateway/.venv/bin/python -B Gateway/scripts/ci-test.py --reports work/m048-gateway-fixed
cd Server
.venv/bin/python -B -m scripts.verify --m04 --rehearsal \
  --gateway-python ../Gateway/.venv/bin/python \
  --build-ca /etc/ssl/certs/ca-certificates.crt
```

Gateway: **220 passed, 2 installed-systemd deselected,89.12s**. Node: **12 telemetry
scenarios +30 INA219 cases PASS**; firmware source unchanged from qualified PR #11.
Repository checks:25 tests for the M04.8 slice (37 including the concurrently
prepared operator-tool fixtures), registry/generators, shell syntax and lint PASS.

The full Server run passed all161 previous cases. The new operational case first
failed because it compared Flux range metadata (`_stop` changes per query), then
exposed an acceptance-probe mismatch with Compose's0444 secrets inside0700 host
directories. The stored data was unchanged. Both causes were fixed: compare all
stored event fields/tags/types, excluding only query metadata; recognize private
ancestor protection without chmod/copying existing secrets. A focused real
operational rerun then **passed in62.33s** with all11 Server/end-to-end operator
probes PASS. Final CI passed all162 cases together; no failing assertion is skipped.

The Gateway quota unit test exposed wall-clock refill under concurrent Docker
load. It now injects a fixed monotonic clock for the zero-elapsed per-device burst,
preserving all quota assertions. Runtime rate limiting is unchanged.

## Operational assertions

- Clean source-only Server copy, new temporary credentials/certificates, uniquely
  named Compose project, loopback ephemeral ports and separately locked Gateway.
- Real verified TLS chain/SAN, MQTT login, consumer readiness, Influx ping,
  Grafana/dashboard and data query; accepted message source time, numeric types
  and stored identity independently verified.
- Force-replaced containers model software replacement. Full `down`/`up` tests
  orderly shutdown and startup with the same persistent volume names/creation
  identities and the same accepted event values. Gateway replay survives too.
- Existing full pipeline tests qualify upstream outage → durable outbox → process
  termination/restart → exact byte/UUID/time recovery → Server dedup/Influx storage.
- New fake-command AP tests cover existing/missing interface, wrong phy/ownership/
  subnet, absent STA association and default inspection. Configuration tests cover
  channel assumptions, DHCP conflict, missing synchronization, malformed settings,
  wrong listener/TLS policy and startup ordering. No host network command mutates
  real interfaces in these tests.
- AP startup waits for network-online and retries failures. DHCP/broker depend on
  the additive guard; chrony uses the existing daemon ordered after AP creation;
  Gateway waits for synchronized chrony. Real systemd/radio behavior is pending.

Private evidence: work/m048-gateway-fixed.log, work/m048-operational-qualified.log,
work/m048-rehearsal-fixed.log, and retained isolated volume data. The first failed
project was datn-verify-0407188f5d; the repaired operational rehearsal reused only
owned datn-verify-d9d682d68e. All seven of the latter project's volumes remain.
Only those owned containers/networks were stopped/removed, without volume deletion.

Source mapping verified: compose.yaml supports configurable host→TLS8883;
standalone example defaults8883; cohosted example/provisioning selects8884.
This is source evidence, not observation of the actual VMware mapping.

No installed datn-server project, physical service/network, credential, previous
untracked report or historical database was changed. MQTT PUBACK remains distinct
from Gateway durable acceptance, Server inbox commit and Influx storage. No
end-to-end exactly-once guarantee is claimed.

Remaining hardware checks: AP+STA/regulatory combinations and channel changes,
real DHCP exchange, Pi NTP serving/cold boot, privileged nft packet flow, physical
TLS endpoint reachability, actual installed systemd/reboot and sensor/OTA behavior.
