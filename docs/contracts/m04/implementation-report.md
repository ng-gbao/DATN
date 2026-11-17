# Milestone 04.2 backend implementation

Approved baseline: PR #9, merge `f97749e0f01169880833e1d6b5f27c9cdcca2309`.
Implementation branch: `feat/m04-c3-telemetry-contract`.
Source implementation only; the installed testbed has not been deployed or restarted.

## Implemented behavior

Both backends enforce all 30 [registry](measurements.json) fields, exact numeric
bounds (including exclusive INA219 endpoints), integer-valued numbers, sensor
contradictions and diagnostics-only status anchors. node_01 accepts all fields;
node_02 remains gas-only. Missing optional flags remain valid. Legacy timestamps,
uppercase UUIDs, source/forwarded envelopes and partial measurements remain valid.

Server validates strict UTF-8, unique keys and exact forwarded metadata without
arrival-time freshness checks. Influx integer/float encoding is selected by field
name, independently of device identity. Tags, metadata, source nanoseconds,
first-payload-wins inbox identity and deterministic retry lines are preserved.

Gateway decodes strict UTF-8 before JSON parsing (rejecting UTF-16/32 and BOM),
then validates the schema and exact numeric values, topic/identity, permissions,
diagnostics and freshness before atomic SQLite acceptance. Rate/quota order,
2048-byte admission, replay keys and all storage/retry budgets remain unchanged.
JSON fractional numbers use Decimal so values such as `2.0000000000000000001`
cannot round into valid gas integers. The outbox serializer preserves those
validated decimal numbers in the committed payload; its transaction, capacity,
acknowledgment and retry logic is unchanged. Existing stored rows are not rewritten.

The obsolete node_01 AQI negative is replaced by node_02 temperature in AT11,
the seeded integration scenario, and Server negatives. The mock CLI requires
`--device node_02 --scenario sensor` for that profile violation; node_01 mixed
scenarios omit this inapplicable negative. Normal seeded legacy payloads remain.

## Registry integration and packaging

[generate_m04_runtime.py](../../../tools/generate_m04_runtime.py) combines the
approved manifest with one [validation template](../../../tools/telemetry_runtime.py).
It produces self-contained [Server](../../../Server/server/telemetry.py) and
[Gateway](../../../Gateway/src/gateway/telemetry.py) modules. Runtime imports need
no repository-relative documentation path or additional dependency.

Run `python3 -B tools/generate_m04_runtime.py` after an approved registry/template
change. `--check` verifies both modules byte-for-byte plus Gateway schema bounds,
enumerations and device permissions. Repository Security CI discovers the drift
regression automatically. The existing Server Dockerfile copies the complete
`server/` package, including the generated module; the real image build and
mixed-field consumer/storage test exercise that packaging.

Isolated runners copy only public contract artifacts into their temporary test
trees. Fixtures are read from the canonical bundle in a full checkout and from
that copy in component sandboxes. Historical fixture `current_*` expectations
are unchanged. The verifier's new `--target` path checks actual extended
validators; `--current` retains its 04.1 baseline meaning and belongs on the
pinned historical checkout.

## Verification

Executed locally on Ubuntu VMware, Python 3.13.5; all checks below passed.
CI run links and the final commit are recorded in the implementation pull request.

| Check | Actual result |
| --- | --- |
| Gateway unit run | 180 passed |
| Gateway complete isolated run | 212 passed, 2 installed-systemd tests deselected; 117.50 seconds |
| Server final unit suite | 131 passed; 15 integration tests deselected |
| Server disposable Docker verifier | 140 passed (125 unit + 15 integration); six additional precision/UUID unit cases subsequently passed in the final unit suite |
| Actual mixed storage | Core, all 30 Extended fields, diagnostics-only and legacy gas stored; annotated Influx CSV verifies integer `long` versus float `double` types for every field; case retries and repeated committed lines retain point identity |
| Server bounded synthetic workload | 200 unique points stored; 20 duplicate deliveries; 20 invalid inputs rejected; zero pending workload; consumer healthy |
| Contract verification | 30 definitions, 28 catalog cases; default oracle and actual target validators both pass |
| Repository regressions | 13 unittest tests pass, including packaged-module/schema/profile drift |
| Links / whitespace | 189 internal file links resolve; `git diff --check` passes |
| Lint | Server runtime, scripts and tests pass pinned Ruff 0.14.4 |
| Security | 191 tracked paths pass policy; pinned Gitleaks 8.30.1 staged scan and synthetic detection self-test pass |

Gateway bounded stress sent 60 messages at each of 2/5/30 messages per second
per device. Accepted/forwarded/observed counts were 60/60/60, 60/60/60 and
34/34/34 respectively; the last case rejected 26 under the unchanged rate quota.
These are VM measurements, not Raspberry Pi capacity claims. The Server workload
reported 31.67 confirmed unique messages/second including host CLI/polling overhead;
it is a bounded regression run, not sustained capacity evidence.

Gateway JUnit and synthetic stress JSON/CSV are in
`/tmp/datn-m042-gateway-full`; Server synthetic load evidence is in ignored
`Server/work/load-result.json`. Its isolated project was
`datn-verify-cc831ee0ef`; only that project's disposable resources were removed.
The original datn-server containers kept their existing uptime and remained
healthy. The untracked audit report retains SHA-256
`5ff4b93e73a4b2a89ccd9a099da476ee38421f5dc44f09caa1edfce1af4f9cb7`.
All 71 checked firmware, transport/consumer, dashboard, workflow and immutable
registry/schema/fixture files match the approved baseline.

Reproduction from repository root:

```sh
python3 -B tools/check_m04_contract.py
Gateway/.venv/bin/python -B tools/check_m04_contract.py --target
python3 -B tools/generate_m04_runtime.py --check
python3 -B -m unittest discover -s tools -p 'test_*.py'
python3 -B tools/check_links.py
Gateway/.venv/bin/python -B Gateway/scripts/ci-test.py --reports /tmp/m04-gateway-results
```

Use a separate Python 3.13 environment with `Server/requirements-dev.txt` for
`python -m ruff check server scripts tests`,
`python -m pytest -q -m 'not integration'`, and `python -B -m scripts.verify`
from `Server/`. The verifier creates a unique `datn-verify-*` Compose project,
temporary credentials, free ports, independent volumes and image; it cleans only
that disposable project's containers/volumes. Never run Server integration tests
directly against the installed Compose project. Gateway's runner similarly
owns its temporary brokers, ports, credentials and databases; installed-systemd
tests stay deselected.

## Changed files

| Area | Files and purpose |
| --- | --- |
| Server runtime | `Server/server/validation.py`, `storage.py`, generated `telemetry.py`: fields, semantics, per-field encoding |
| Server verification | `Server/tests/test_core.py`, `test_m04.py`, `test_integration.py`; `Server/scripts/verify.py`: fixtures, bounds, types, durable regressions and sandbox fixture packaging |
| Gateway runtime/config | `Gateway/config/common.toml`, `node_data.schema.json`; `Gateway/src/gateway/processing.py`, `outbox.py`, generated `telemetry.py`: extended validation and decimal-safe payload serialization |
| Gateway verification | `Gateway/scripts/node.py`, `ci-test.py`; `Gateway/tests/unit/test_m04.py`, `Gateway/tests/integration/test_acceptance.py`, `test_m04_brokers.py`: genuine unauthorized pair, fixture matrix and isolated mixed forwarding |
| Shared tooling | `tools/generate_m04_runtime.py`, `telemetry_runtime.py`, `test_m04_runtime.py`, `check_m04_contract.py`: generation, drift regression and target verification |
| Documentation | This report, contract README, `docs/REPOSITORY_CHECKS.md`, both existing Server interface documents, `Gateway/docs/SRS.md`: status, reproduction and scope |

## Transport and operational limitations

Strict UTF-8 is implemented. Input QoS/retain enforcement remains incomplete:
Gateway's callback admission retains only topic/payload and drops delivery flags;
the local broker does not prohibit retained publication. A QoS 1 subscription
does not upgrade QoS 0, and a live retained publication need not arrive with the
retain flag set. No active broker, session, automatic acknowledgment or application
receipt protocol is changed. No claim of full transport conformance or end-to-end
exactly-once delivery is made.

Follow-up tests must publish QoS 0 to an isolated broker and verify rejection
before durable acceptance, and test both live retained publications and delivery
to a fresh subscriber. A broker-side retained-publication prohibition must be
tested independently from callback flag checks. Keep QoS 1 non-retained positive,
outbox retry and broker-authentication regressions.

Backend checks cannot prove actual sensor sampling, calibration, hardware shunt
settings, sample age or UTC synchronization. Those remain producer/hardware
obligations. Physical Node MQTT publishing, network reachability, Pi AP+STA,
credentials provisioning, power-loss behavior and Grafana expansion are not
implemented or claimed tested here.

## Deployment order and next milestone

Review and merge this implementation PR before any deployment. A later explicitly
approved operation must deploy Server validation/writer support first, verify its
image and durable inbox health, then deploy Gateway schema/runtime together.
Keep every existing database, broker persistence file, volume and credential.
Do not enable new producers against an old Server: the broker may acknowledge a
message that the old consumer subsequently rejects after Gateway removes its row.

Rollback must first stop newly enabled producer fields; never roll the Server
back while a Gateway can emit the new fields. Do not reset queues or rewrite
history to roll back. Review pending mixed payloads before a downgrade.

Milestone 04.3 should implement the Windows ESP32-C3 Core MQTT publisher after
backend deployment readiness, identity handoff, network/authentication and UTC
access are deliberately prepared. Verify omission/age/status policies, stable
UUID/timestamp retries, and isolated end-to-end storage. Resolve ingress transport
qualification separately before claiming physical transport conformance. No
04.3 firmware, Pi or dashboard work is performed in this milestone.
