# M04.4 source transport qualification

Runtime callback admission now keeps source QoS and retain metadata through the
bounded ingress queue. The worker checks it after topic/identity/rate admission
and before JSON/durable acceptance: SOURCE_QOS_NOT_SUPPORTED for non-QoS1,
RETAINED_PUBLICATION for stored retained delivery. Missing callback metadata
fails closed. Forward QoS1 is not evidence of source QoS1.

Fresh test-broker provisioning prohibits retain and limits max QoS to1. No active
broker file is edited; existing deployed configurations require the separate
reviewed deployment procedure. Live MQTT3.1.1 forwarding may clear retain, so
subscriber flag checks alone cannot enforce originally non-retained publication.
The broker prohibition is necessary. Previously stored retained values must be
inspected/quarantined during deployment; do not silently delete live history.

The isolated test suite independently proves live retained attempts do not arrive,
a fresh subscriber obtains no value from that attempt, and an explicitly permissive
legacy test broker can deliver retain=true to a new subscription, which the real
Gateway rejects before SQLite acceptance. The permissive setting exists only in
that test sandbox and is restored afterward. Positive QoS1/partial Core, JSON
rejections, exact ACL, TLS validation, atomic replay/outbox, crash/restart, retry
and existing Server dedup coverage remain.

Verified command: `Gateway/.venv/bin/python -B Gateway/scripts/ci-test.py --reports
work/gateway-m044` from repository root. Result: 220 passed, 2 installed-systemd
tests deselected, 88.28 seconds. Unit slice:185 passed. These are cloud x86 tests,
not Raspberry Pi runtime qualification. Local automatic ACK/clean-session ingress
still has a pre-acceptance loss window; no application receipt or exactly-once
claim was added.
