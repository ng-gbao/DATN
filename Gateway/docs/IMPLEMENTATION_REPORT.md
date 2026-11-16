# Original implementation report

This records the original implementation. Historical raw artifacts are preserved in
`.local/history/pre-refactor/`; current test artifacts are in `.local/reports/`.
Paths below have been updated for the structural refactor; see [REFACTOR.md](REFACTOR.md).

## Delivered

Implemented and executed the complete VM MVP: Python gateway pipeline, independently
authenticated local broker, separate TLS server broker, seeded node and receiver
CLIs, persistent SQLite replay state, reason-coded JSONL, machine-readable counters,
systemd user services, reproducible scripts, unit/security/integration/stress tests,
and Raspberry Pi deployment documentation.

All AT-01 through AT-25 passed in the full executed VM suite: 50 cases, zero
failures/errors/skips. See .local/history/pre-refactor/test-results.md for the individual acceptance matrix,
.local/history/pre-refactor/all-tests.xml for assertions/outcomes, and .local/history/pre-refactor/all-tests.log for the command output.
Standalone CLI smoke also delivered six of six messages (three per device)
through the installed systemd processing service: .local/history/pre-refactor/cli-smoke.json and .local/history/pre-refactor/cli-*.log.

All three project services are enabled and active in the user manager:
simugw-local, simugw-server, simugw-processing. They run as shazy, never root,
with NoNewPrivileges, private temporary directories and 0077 umask. The local
listener is 127.0.0.1:1883; TLS server is 127.0.0.1:8883.
No unrelated service, system Python, host machine, router or network configuration
was modified. No reboot or privileged package install was performed.

## Environment and versions

Ubuntu 26.04.1 LTS VMware guest, x86_64, kernel 7.0.0-34-generic.
System Python 3.14.4 preserved. Application Python 3.13.5, Paho MQTT 2.2.0,
jsonschema 4.26.0, pytest 9.2.0, Mosquitto 2.0.22.
Exact installed Python packages: requirements.lock and .local/history/pre-refactor/test-results.md.
OS/runtime/tool inventory: .local/history/pre-refactor/environment.txt. Downloaded broker package checksums:
.local/history/pre-refactor/broker-packages.sha256. Broker packages were extracted inside .tools without
system package installation; shared dependencies remain project-local.

## Executed validation and failures fixed

1. Discovery: no existing Mosquitto or occupied 1883/8883; inspected running services
   and listeners before provisioning. sudo -n true returned "interactive
   authentication is required". VMware Tools identifies the guest, but vmrun is
   absent and guest tools cannot establish a host snapshot/rollback guarantee.
   Chose unprivileged project-local tooling and user units.
2. System Python venv creation initially failed because ensurepip was unavailable.
   Avoided changing system Python; fetched a SHA256-verified uv wheel from PyPI,
   installed managed CPython 3.13.5 and created its separate seeded venv.
3. Mosquitto initially lacked libdlt.so.3/libwebsockets.so.19. Inspected ldd,
   downloaded the corresponding distro packages and extracted locally.
4. Initial broker tests failed because Python 3.13/OpenSSL strictly rejected the
   test CA: "CA cert does not include key usage extension". Corrected certificate
   generation to include critical CA constraints and keyCertSign/cRLSign.
   Reissued the leaf, restarted the owned mock server and verified TLS 1.3.
   Kept hostname/certificate verification on. Both wrong CA and wrong hostname
   rejection are exercised. Initial failure traces retained as .local/history/pre-refactor/initial-*-failure.log.
5. Interrupted the superseded failing run; pytest emitted a teardown KeyError on
   interruption. This was an interrupted diagnostic run, not a passing run.
   Fresh integration and whole-suite runs completed normally. One diagnostic
   log was contaminated by overlapping old/new output; the authoritative clean
   final evidence is .local/history/pre-refactor/all-tests.xml/all-tests.log.
6. Pytest's initial failure rendering included generated mock credentials.
   Added protected fixture representation and redacted their values from retained
   report files; generated secrets remain ignored/protected, with no Git commit.
7. A second complete run exposed two test-observation races (48 PASS, 2 FAIL):
   JSONL is flushed before the atomic summary replacement, so an assertion could
   see no summary or the pre-restart summary. Per-test terminal logs and eventual
   counters proved correct processing. Added bounded waits for the unchanged exact
   expected counters before assertion. Retained .local/history/pre-refactor/summary-race-failure.xml/log; reran
   the two failures and the complete regression suite.
8. Verified user unit syntax and bash scripts. systemd-analyze also warned about
   an unrelated existing spice-vdagent unit's Install section; it was not modified.
   A permission audit identified a non-secret test lock created with the shell's
   default mode; set it to 0600 and added umask 077 to the test runner.

## How to reproduce

From the project root:

```bash
bash scripts/bootstrap.sh
.venv/bin/python scripts/install-user-services.py
bash scripts/test.sh
systemctl --user enable --now simugw-processing
```

.local/history/pre-refactor/bootstrap.log records a successful bootstrap rerun. The test runner stops only the
project gateway, tests the real owned brokers (including a controlled outage),
writes reports, and restores processing afterwards. It takes a lock to prevent
overlapping suites. Do not publish unrelated test traffic during execution.
.local/history/pre-refactor/regression-1.xml/log preserve the first complete passing suite; .local/history/pre-refactor/all-tests.xml/log
record the latest rerun. .local/history/pre-refactor/evidence/ preserves gateway logs/summaries,
receiver data and process logs for each broker-backed test.

## Performance

tests/stress/test_stress.py runs two concurrent publishers at 2, 5 and 30 msg/s per
device, 30 messages each, seed 100/101. It checks exact sent/received totals,
accepted/rejected balance, receiver/confirmed totals and absence of forward errors.
The 30 msg/s scenario verifies positive rate rejection. Latency uses monotonic
processing-to-terminal duration; CPU is process ticks; RSS sampled every 50 ms.
See .local/history/pre-refactor/performance.md and .local/history/pre-refactor/stress-*.json/CSV for measured results and limitations.
These are short VM functional stress tests, not Pi or maximum-capacity benchmarks.

## Deployment delta and remaining issues

No unresolved MVP test failures or external blockers remain for the VM testbed.
Physical Raspberry Pi/ARM execution and real node/server deployment are NOT RUN.
DEPLOY_PI.md covers Debian Python/venv, dedicated service user, real CA/credentials,
network listener review, clock synchronization, smoke/security checks and rollback.
config/simugw-pi.service is an unprivileged system-level template.

Boot/reboot testing is NOT RUN: no agreed snapshot/rollback path. The tested VM
units start when the user manager starts; automatic unattended boot requires
administrator-managed linger or system-level units. Neither was changed.
Passwordless sudo was unavailable, but this did not block user-service MVP testing.
Credentials and certificates are test-only; renew expired test certificates locally.
Production requires new credentials and the actual server's trusted CA.

QoS 1 permits duplicates. PUBACK confirms broker delivery only. Failed/timeout
accepted IDs remain in replay state for 600 seconds, so a retry is rejected;
delivery can be ambiguous after a timeout. There is no durable outbox, ingress
persistence or exactly-once claim. Queue saturation drops input with explicit
INGRESS_QUEUE_FULL logging. Counters cover processed input and reset on restart;
replay survives. The mock receiver labels duplicates; real consumers must implement
idempotent handling. Source SRS and schema were not altered.
