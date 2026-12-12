# M06.4 Local Release Qualification

**PASS. Ready for promotion to main on local software evidence.** Testing used the
M06.3 integration commit `6fbde9777eb14ec8d68fe7237ec0541da3d93ced`. The
qualification commit changes only this report. No production software was
changed or restarted. The protected deployment tag remains on the qualified
hardware baseline.

| Local check | Result |
|---|---|
| Gateway | 185 unit, 32 broker-backed integration and 3 stress cases passed. Two installed-systemd cases were excluded by the isolated CI runner. |
| Wi-Fi Manager | 12 passed against the tracked M06.2.1 source and verified SHA-256. |
| Server | 131 unit and 31 integration cases passed, including the deployment rehearsal, persistent Inbox recovery, backup/restore, Grafana, and the M04 end-to-end pipeline. Lint passed. |
| End-to-end acceptance evidence | The existing 30+1 burst produced 11 stored UUIDs and 20 rate-rejected UUIDs absent from InfluxDB. An augmented run of the existing outage case matched 3 recovered UUIDs, both timestamps, and 33 measurement values against committed Outbox payloads. |
| ESP32-C3 | 12 portable reference cases and 30 INA219 host cases passed. USB and OTA both built with compile-only settings. Each used 1,236,175 of 1,966,080 flash bytes and 43,040 of 327,680 static RAM bytes. |
| Repository and deployment | 39 tools tests passed. Contract, generator, syntax, Compose, workflow paths, deployment-plan, firmware manifest and secret checks passed. |

The sole build warning class came from the pinned DFRobot ENS160 library
(deprecated enum bitwise conversion, once per firmware build). The portable
MQTT tests exercise the reference helpers; the active publisher was reviewed
and compiled. The first Server build hit a concurrent image-tag export
collision. Compose serialization resolved it and the complete Server suite
passed in a new disposable project. The installer correctly rejected
unresolved template settings. Its dry-run passed with the existing reviewed
synthetic settings. No source regression or product fix was required.

The test harnesses used loopback ports, dedicated SQLite and Docker storage,
synthetic credentials, and fresh TLS material. Campaign resources were removed.
Production service identities, start times, configured volume identities, and
checked configuration hashes matched preflight. Detailed logs and machine-readable
results are stored in the ignored M06.4 report directory.

Remote GitHub Actions and physical deployment of this candidate were **NOT
TESTED**. Physical Wi-Fi transitions remain **BLOCKED** pending independent Pi
management access and availability of both saved upstreams. Adaptive Resource
Management remains **NOT IMPLEMENTED**. The isolated results do not change
the historical physical qualification or establish exactly-once delivery.
