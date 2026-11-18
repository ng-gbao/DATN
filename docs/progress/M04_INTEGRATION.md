# M04.6 isolated end-to-end evidence

Verified locally in the managed x86-64 Cloud environment with Python3.13.5,
Docker29.9.2, Mosquitto2.0.22, Influx2.7.12 and Grafana11.6.12.

```sh
cd Server
.venv/bin/python -B -m scripts.verify --m04 --gateway-python ../Gateway/.venv/bin/python \
  --build-ca /etc/ssl/certs/ca-certificates.crt --keep
```

Actual result: **161 passed in161.95s** (131 unit +30 integration). All146 prior
Server cases remain included. The extra15 cases execute the real Gateway process
with its separately locked Python/Paho environment, an authenticated disposable
Node broker and the existing verified-TLS Server stack. Native Node firmware is
not executed in this simulation; Node MQTT/clock/radio hardware remains pending.

- Legacy node_01/node_02, complete and partial Core, all Extended and anchored
  diagnostics-only source messages pass actual Gateway→TLS→Server→Influx.
- Annotated Influx CSV checks every provided field's integer/float type, values,
  original timestamp text/event time, device/Gateway/message tags and absent keys.
- Invalid JSON, unknown fields, unauthorized fields, topic mismatch, invalid UTC,
  QoS0, invalid credentials, unknown identity, wrong-topic ACL and retained attempts
  cannot reach storage. Positive traffic remains admissible afterward.
- Three messages persist during upstream broker outage, including distinct IDs at
  identical source time. Gateway SIGKILL/restart preserves exact committed bytes;
  reconnect drains without a new Node publication or regenerated processed_at.
- Case replay remains rejected after recovery; repeated MQTT upstream delivery
  plus consumer restart preserves Server point identity with no duplicates.
- New `m04-telemetry` dashboard queries run for both registered devices. Raw and
  calibrated temperatures are separate; INA219 labels explicitly mean peripheral
  rail. Status/presence/availability and source sample ages remain diagnostics,
  not fabricated connectivity/network/security signals. The legacy dashboard
  remains unchanged. Missing readings are not zero-filled.
- Existing TLS/auth/ACL, SQLite durability/capacity/crash-window, Influx storage,
  Grafana permissions, full backup/restore and consumer-retry regressions pass.

A subsequent bounded Server workload stored200 unique messages from two devices,
deduplicated20 deliveries and rejected20 malformed inputs. Workload backlog0,
consumer healthy. Confirmed unique storage139.0messages/s over1.439s; publish
phase0.184s. This includes host CLI/poll overhead, bypasses Gateway rate limiting,
and is not a sustained capacity benchmark or Raspberry Pi performance claim.
The Gateway stress suite separately preserves its default5/s burst10 policy.

Private logs/evidence: `work/server-m046-second.log`,
`Server/work/load-result.json`; isolated project `datn-verify-fcadd4595f`.
The first startup exposed private-umask Grafana asset permissions; the verifier
now normalizes only public bind-mounted assets. It excludes venv/runtime/tool
folders and private M04 fixtures from build contexts. No credential permission is
weakened. All generated secrets are new and sandbox-local.

No installed service, physical network or production state was changed. Cleanup
stops/removes only generated containers/networks and **retains Docker volumes**,
including restore-test volumes. No volume deletion or data reset is performed.
Branch-protection inspection returned403 (integration administration unavailable);
no new path-based skipping is introduced on that unverifiable assumption.
