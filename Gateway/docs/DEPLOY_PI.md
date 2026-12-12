# Raspberry Pi Zero 2W deployment (not executed on physical hardware)

Current repository: `https://github.com/ng-gbao/DATN.git`. Run Gateway commands
from `Gateway/`; read [deployment modes](../../docs/DEPLOYMENT_MODES.md) before
choosing the reachable VM DNS/IP and **host-published** TLS port. The physical
step is planned Milestone 04, not performed by repository maintenance.

Target: Debian 13 ARM64, Python 3.13.5 in a dedicated venv. The VM benchmark is
not a Pi benchmark. Do not copy the x86 .venv or extracted VM binaries onto Pi.

1. Record a rollback/image backup, OS release, architecture, Python patch version,
   available RAM/disk, active services and occupied ports. Do not replace existing
   brokers or network configuration without reviewing their ownership/configuration.
2. Install Debian's python3.13, python3.13-venv and mosquitto with the system
   administrator. Verify python3.13 --version; if the distro patch differs, record it
   and run the full compatibility suite (AT25 in the VM pins 3.13.5 explicitly).
   Prefer supported security patches for real deployments; validate the actual version.
3. Create a non-login simugw service account. Copy src/, config/, scripts/,
   requirements.lock and config/simugw-pi.service into /opt/simugw, owned by root.
   Build /opt/simugw/.venv with python3.13 -m venv and install requirements.lock.
   Run .venv/bin/python -m pip check. Production can omit pytest after validation.
4. Review config/common.toml and config/pi.toml. Replace mqtt.example.invalid with
   the actual server DNS name matching its certificate SAN. Install only the
   trusted server public CA at /etc/simugw/server-ca.crt. Never deploy test CA keys
   or disable verification. Gateway code and topics remain identical.
5. Provision unique node passwords in the local broker's protected password file
   using mosquitto_passwd. Use config/local.acl. Disable anonymous access and
   set a listener appropriate to the intended node network. On the Pi, a loopback
   listener alone cannot accept physical ESP32 connections; selecting a network
   listener is an administrator deployment decision outside this VM's scope.
   Do not disturb unrelated listeners. Protect files and make them readable only
   by the broker account. Node username must equal device_id.
6. Provision a publish-only gateway account on the real TLS server and a separate
   read-only receiver account for smoke testing. Local gateway account is read-only
   node/+/data. Create /etc/simugw/gateway.env (root-owned, 0600):
   GW_LOCAL_MQTT_USERNAME, GW_LOCAL_MQTT_PASSWORD, GW_SERVER_MQTT_USERNAME,
   GW_SERVER_MQTT_PASSWORD. Use [config/gateway.env.example](../config/gateway.env.example) as the public
   template; securely supply the real Server publish-only account and local
   credentials. Empty example passwords cannot authenticate. Never copy test
   credentials or commit/print the filled environment file.
7. Install config/simugw-pi.service as /etc/systemd/system/simugw-processing.service.
   Run systemctl daemon-reload, then enable --now simugw-processing.
   StateDirectory and LogsDirectory create writable paths for simugw; source remains
   read-only. Verify with systemctl status and journalctl -u simugw-processing.
8. Synchronize Pi and node clocks. Generate one valid fresh payload per node; use
   a TLS receiver to verify exact source fields, gw_01, processed_at, QoS behavior.
   Test incorrect passwords/topics, malformed and stale data, repeated IDs, gateway
   restart with repeated ID, and controlled server outage/reconnect. Confirm counters
   against JSONL and receiver IDs. Never use the example timestamps in the SRS.
9. Repeat CPU/RAM/latency measurements on Pi under expected rates before rollout.
   Confirm reliable shutdown, service restart, log rotation/disk budget, credentials
   renewal and boot recovery. Reboot only with an agreed rollback path.

For a full testbed on a Debian ARM machine, install Mosquitto via the distro and
use scripts/provision.py to generate new local-only test credentials/certificates,
then run scripts/ci-test.py for isolated tests from a login account. Install
user services separately only for a deliberate persistent testbed.
The downloaded Ubuntu binary fallback in bootstrap.sh is VM-specific.
User units start with the user manager; unattended boot requires an administrator
to enable linger or install reviewed system-level units.

Rollback: stop/disable only simugw-processing, remove its unit, daemon-reload, restore
reviewed broker config backup, and preserve state/log evidence. Never purge unrelated
Mosquitto installations. Preserve replay DB when restarting/upgrading; deliberate
removal resets anti-replay history.

Not validated here: ARM execution, Pi resource limits, real ESP32 firmware/time sync,
radio/AP/STA networking, real server credentials/CA, physical reboot and boot ordering.

## Audit resource controls (VM verified; physical Pi verification still required)

The provisional runtime budgets are 128 MiB gateway RSS, 256 MiB generated
application data and 32 MiB application JSONL retention. They are engineering
targets, not proof that Debian, Mosquitto and Python fit every 512 MB installation.
An 8 GB microSD is the **whole OS disk**; measure the installed Debian image,
packages, journal, swap policy and available space before rollout. Never copy VM
caches, reports, backups, test credentials, `.tools` or the x86 venv to the Pi.

The Pi gateway unit supplies MemoryHigh=96M, MemoryMax=128M, MemorySwapMax=0.
These cgroup accounting limits include more than RSS. Review an independent
64 MiB local broker cgroup limit; do not place the entire machine under 512 MB.
Copy the reviewed directives in `config/broker-limits.conf` into the Pi's project
broker configuration: packet 8192 bytes, payload 4096 bytes, queued bytes 1 MiB,
queued messages 1000, broker heap 32 MiB and 32 connections. The processing
callback admits at most 2048 bytes, and its queue charges payload/topic bytes
plus 256 bytes per item against a 1 MiB budget, also capped at 1000 items.
The broker allowance permits explicit application size rejection and accommodates
MQTT headers and forwarded metadata; it does not raise the telemetry contract.
Retain password authentication and the existing exact-topic ACLs.

Keep `tls_enabled = true`. The default `tls_trust = "ca_file"` behavior requires a
valid CA file. To choose system roots explicitly set `tls_trust = "system"`;
certificate and hostname verification remain mandatory in both modes. A private
server CA must be installed into the chosen trust store. Empty CA configuration
alone is an error. Only extended UTC timestamps with uppercase T/Z, seconds and
optional decimal fractions are supported; offsets, basic/week dates, leap
seconds and invalid calendar dates are rejected.

JSONL uses 4 MiB files and seven backups (32 MiB total). Retention deletes the
oldest rotated runtime file, so archive evidence externally according to the
operator's policy. Tests preserve pre-existing evidence before changing files.
Repeated rate/queue overload records aggregate at most once per second with exact
`count` fields; counters remain exact. Successful telemetry still logs acceptance
and final outcome. SQLite defaults to a 64 MiB page limit, 128-page automatic WAL
checkpoints and a 1 MiB retained journal target. WAL can transiently exceed that
journal target, especially if an external reader pins a snapshot. The runtime
checks owned log/state/summary files against 256 MiB and exits with STORAGE_ERROR
on a storage failure; it never resets replay state to recover space. Restore
capacity/permissions before restarting, rather than allowing a restart loop.
Reports/test fixtures are not production runtime data; archive their evidence
separately and do not deploy those directories.

Read the current gateway summary's `health` and connection/subscription fields.
`systemctl active` alone means the process is running. `started` is emitted only
after both MQTT paths are ready; disconnects report degraded and reconnects
require another SUBACK. Summary files can outlive a process: correlate with the
current systemd invocation and verify fresh end-to-end traffic. See AUDIT_FIX.md
for executed VM measurements and remaining physical hardware checks.


## Milestone 03 durable state deployment

Deploy `src/gateway/outbox.py` with the other source modules and the new
`[outbox]` section in common.toml. The Pi profile already locates shared
replay/outbox state at `/var/lib/simugw/replay.sqlite3`; preserve that database
when upgrading. Stop publishers for cutover, take a verified online SQLite backup
and protect it. The migration adds tables/indexes and retains existing replay
values. Never replace the database with an older snapshot to undo code changes.
Use a local, writable filesystem with working fsync, not a network share.

Start with the documented limits (10000 pending / 8 MiB payloads / 64 MiB main
DB / 4 MiB WAL pressure / 16 MiB free reserve / 10 attempts per second). These
are provisional budgets, not hardware sizing results. Tune only after measuring
the Pi's complete workload. FULL WAL commits favor recovery at the cost of
microSD writes; maintain free space, short diagnostic reads and backups. An
outage beyond capacity refuses new messages explicitly; the present Node PUBACK
does not prove Gateway acceptance.

Run `scripts/ci-test.py --unit-only` on the Pi's installed Python/SQLite, with the existing AT25
version assertion reviewed if the distro uses a newer supported Python patch.
Run bounded tests for both sensors, TLS/ACL, outbox capacity, Server isolation,
queue drain, SIGTERM and controlled SIGKILL, checking actual Influx IDs and
Grafana. Measure CPU/RSS/cgroup memory, WAL/main file sizes, recovery duration and
`/proc/<pid>/io` under normal and offline workloads. Keep the existing service
memory limits unless hardware evidence justifies changing them. Test boot,
clock synchronization, Wi-Fi AP/STA behavior and a separately approved physical
power-loss experiment on backed-up hardware. No VM result establishes SD-card
power-loss protection or endurance.

Use the exact safe code rollback sequence in
[DURABLE_OUTBOX_REPORT.md](DURABLE_OUTBOX_REPORT.md): pause publishers, drain,
stop the owner, verify zero pending, back up the latest state, then restore old
source. If pending cannot drain, freeze and preserve the new code plus complete
SQLite state; do not resume the old processor over pending records.


## Verified native Wi-Fi and AP files

These source files describe the layout used on the qualified hardware and the
M06.3 integration candidate. The candidate Wi-Fi Manager includes the locally
tested M06.2.1 cooldown. Physical Wi-Fi failover and offline cold boot remain
pending. Installation and service activation are separate operator actions.

| Tracked file | Native destination |
|---|---|
| [Wi-Fi Manager](../scripts/datn-wifi-manager.py) | `/usr/local/sbin/datn-wifi-manager.py` |
| [Wi-Fi Manager unit](../config/datn-wifi-manager.service) | `/etc/systemd/system/datn-wifi-manager.service` |
| [AP initialization](../scripts/datn-ap-init.sh) | `/usr/local/sbin/datn-ap-init.sh` |
| [AP initialization unit](../config/datn-ap-init.service) | `/etc/systemd/system/datn-ap-init.service` |
| [AP channel synchronization](../scripts/datn-ap-channel.sh) | `/usr/local/sbin/datn-ap-channel.sh` |
| [hostapd drop-in](../config/hostapd.service.d/datn.conf) | `/etc/systemd/system/hostapd.service.d/datn.conf` |
| [AP ordering drop-in](../config/datn-ap-dependent.conf) | `/etc/systemd/system/{dnsmasq,mosquitto}.service.d/datn.conf` and `/etc/systemd/system/chrony.service.d/datn-ap.conf` |
| [Chrony AP supplement](../config/chrony-ap.conf) | `/etc/chrony/conf.d/datn.conf` |

Use the existing [M04 public templates](../../deploy/m04/README.md) as a
reference for hostapd, DHCP, authenticated local Mosquitto, ACLs, and interface
ownership. The M04 bundle has separate service names and installation paths.
Review the native service layout before applying any template, and preserve live
private configuration. The channel hook updates only the `channel=` entry in
the installed hostapd configuration when called with `--apply`. An offline AP
start uses channel 6. The public scripts expect `wlan0`, virtual `wlan1`, and the
isolated `192.168.50.0/24` topology. Confirm hardware support, regulatory
country, saved upstream profiles, AP PSK, DHCP lease scope, trusted upstream
time, protected credentials and CA, and the LAN-bound Server endpoint privately.
On the verified Pi, memory-controller enforcement required reviewing the
kernel boot configuration. Verify effective cgroup limits before rollout.

From `Gateway/`, run the isolated policy harness with
`python3.13 -B tests/wifi_manager_regression.py`. It uses mocked commands and
monotonic time against the repository source.
