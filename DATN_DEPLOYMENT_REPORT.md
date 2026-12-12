# DATN deployment report

Checkpoint: 2026-12-02T16:36:12+00:00. **The production path and both-host reboot recovery are verified with real Node data.**
`orenjikun` testing was explicitly skipped by the user. ENS160 warm-up verification was also explicitly skipped by the user;
its last observed status was 2, and no valid gas measurements are claimed.

Repository publication: `deploy/verified-hardware-20261203` preserves this tested
hardware implementation separately from later software qualification work on
`main`. Credentials, live databases, build output and private test evidence are
excluded from Git.

## 1. Deployed architecture

```text
ESP32-C3 / firmware 1.3.0
  BME280 + AHT2x + ENS160 + INA219 + OLED
  hikari Wi-Fi → authenticated MQTT 3.1.1, QoS 1, retain=false
                  |
Pi lumina: wlan1 192.168.50.1, wlan0 192.168.1.240
  hostapd + dnsmasq + Local Mosquitto
  /opt/simugw → validation/replay → SQLite Outbox
  chrony serves Node time on AP-only UDP 123
                  |
                  | verified MQTT TLS: mosquitto:8884
                  v
Ubuntu VMware shazyVM: ens33 192.168.1.165
  datn-server: Mosquitto → Consumer → InfluxDB → Grafana
```

The Node needs no Internet route, DNS, NAT or IP forwarding. Pi IP forwarding
remains 0. No cloud deployment or dynamic Server discovery was introduced.

## 2. Actual status and acceptance

| Component/requirement | Status | Verified behavior or limit |
| --- | --- | --- |
| Physical ESP32-C3 | PASS | USB chip/MAC matched the live sensor assembly; firmware 1.3.0 runs |
| Real sensors | PASS | BME280, AHT2x and INA219 readings verified by UART, HTTP, MQTT and stored data |
| ENS160 gas measurements | NOT TESTED | Warm-up/status checks skipped at user request; last status 2; gas values correctly omitted |
| Node Wi-Fi | PASS | Authenticated to hikari, DHCP 192.168.50.142; reconnects after AP/Pi interruption |
| Node MQTT | PASS | Authenticated QoS 1 publishing, exact node/node_01/data topic, retain=false |
| Local broker auth/ACL | PASS | Anonymous denied; node_01 cross-topic writes/read access denied against live traffic |
| Gateway systemd runtime | PASS | Enabled/active as existing simugw account; root-owned code, fresh native venv |
| Validation | PASS | Real Core payloads accepted; 180 Pi unit tests; strict schema/rate/device restrictions retained |
| Gateway TLS forwarding | PASS | Validated CA/hostname and actual message forwarding to Server |
| SQLite Outbox | PASS | Real outage accumulation, process-restart persistence, drain and exact Influx values verified |
| Replay protection | PASS | Replayed a real pre-restart ID; REPLAY_DETECTED, no duplicate forwarding |
| Server Mosquitto | PASS | Healthy, both expected TCP 8884 bindings; Pi authenticated over TLS |
| Server Consumer | PASS | Healthy, mqtt_ready=true, zero pending/quarantined at checkpoint |
| InfluxDB | PASS | Exact physical UUID, eight measurement values and source timestamps persisted |
| Grafana | PASS | Datasource healthy; all 28 M04 queries succeeded, 16 panels returned recent physical data |
| Automatic saved-profile selection | PASS | Pi boot logs show automatic CONNECT to Ha Linh, then KEEP |
| orenjikun failover/hysteresis | NOT TESTED | Explicitly skipped by user; timer/capture cancelled; profiles unchanged |
| AP with Server offline | PASS | Node/local MQTT and durable acceptance continued during Server outage |
| No-upstream offline cold boot | NOT TESTED | No deliberate boot with both saved Wi-Fi networks unavailable |
| Pi full-pipeline reboot recovery | PASS | All seven services recovered; Node uptime continued and real forwarding resumed |
| Ubuntu final reboot recovery | PASS | Docker waited for IPv4; both MQTT bindings and Consumer health recovered; fresh physical Influx data verified |
| Security | PASS | Live Pi-only firewall rules, TLS verification, authentication, ACLs and enforced memory limits verified |

No synthetic control is presented as physical acceptance. Remaining NOT TESTED
items are not silently counted as PASS.

## 3. Completed work

- Audited repository instructions, Git state, deployment docs, source, contracts,
  current configurations, resources, SSH access and real hardware.
- Restored the Server endpoint and Consumer while retaining the original 330
  delivered records, all named volumes, certificates and database state.
- Deployed official Gateway code under /opt/simugw with a fresh native venv,
  unchanged requirements.lock and successful pip check.
- Added Node Core MQTT and local SNTP using the existing SDK; built USB/OTA and
  flashed the correctly identified C3 over USB without erasing NVS.
- Verified physical UART → MQTT → Gateway → TLS Server → Influx → Grafana data.
- Executed real Server-outage, Gateway-offline-start/restart, replay, AP reconnect
  and Pi full-pipeline reboot tests.
- Preserved the original Pi source, Wi-Fi Manager, saved SSIDs/priorities,
  local broker listeners/ACL/resource limits and Ubuntu simulation services.

## 4. Incomplete work

- ENS160 valid gas measurement verification: skipped at user request because of warm-up time.
- orenjikun automatic switching: skipped at explicit user request.
- Sustained no-upstream cold boot and an independent non-Pi LAN firewall refusal
  test were not performed. Existing live firewall rule ordering was inspected.

## 5. Failure causes and diagnostic evidence

**Server endpoint:** the original Mosquitto container ran with
NetworkSettings.Networks={} and NetworkSettings.Ports={}, although HostConfig
retained both port mappings. Its loopback health check passed, but Consumer DNS
failed and no host TCP 8884 listener existed. This directly explains the initial
endpoint/Consumer failure.

A live network reattachment restored service and survived a broker restart, but
was lost after a subsequent Ubuntu reboot. That first repair was insufficient.
Boot logs also show a real ordering problem:

```text
22:43:23 NetworkManager: startup complete / network-online.target reached
22:43:25 dockerd starts
22:43:27 broker sandbox lookup warning; no broker network join
22:43:28.858 ens33 obtains 192.168.1.165
```

Docker began restoring the LAN-bound broker before its LAN address existed.
The precise internal Docker state-loss mechanism is not proven; both inconsistent
container state and this observed startup race were addressed. A subsequent controlled boot verified successful restoration after the fix.

**Node provisioning:** supplied node_01 credentials were refused by the broker.
After explicit user authorization, only that account was updated. Other hashes
were compared and remained unchanged. Subsequent authentication succeeded.

**OTA:** the old board refused the supplied OTA password before any write.
The device stayed on 1.2.0. USB deployment resolved the upload blocker. Firmware
1.3.0 retains authenticated OTA with the password privately supplied for this build.

**Pi resource limits:** CONFIG_MEMCG=y but cgroup_disable=memory was active;
MemoryMax was configured without a memory controller. This was a real enforcement
gap, resolved and verified after an approved reboot.

## 6. Applied fixes

1. Targeted broker stop/start did not restore its missing attachment. A live
   docker network connect first recovered operation.
2. After recurrence, gracefully stopped and backed up broker data, then recreated
   **only Mosquitto**, using the same image and volumes. No image rebuild, Engine
   restart, volume deletion or stack reset was used.
3. Installed Docker drop-in ExecStartPre=/usr/bin/nm-online -q -t 60. The existing
   startup-only NetworkManager wait had completed before ens33 appeared. The new
   bounded active-connection wait was exercised successfully at the final boot; no
   running network was reconfigured.
4. Gateway unit now Wants mosquitto.service, retaining After ordering and hardening.
5. Replaced client-only systemd-timesyncd with chrony, bound to 192.168.50.1 and
   allowed only for 192.168.50.0/24. The real Node reports successful UTC sync.
6. Added cgroup_enable=memory to the existing Pi boot command line. Live Gateway
   memory.max=134217728 and memory.swap.max=0 now enforce the intended limits.
7. Updated only node_01 with standard mosquitto_passwd, private stdin, an atomic
   file replacement and broker reload, following explicit authorization.
8. Implemented Node QoS 1 Core snapshots, random UUIDv4, millisecond UTC,
   freshness/range omission and a one-snapshot RAM queue capped at 4096 bytes.

The Node uses raw BME280/AHT2x temperatures for the corresponding Core names.
No missing sensor value is replaced with zero/null. Environmental samples older
than 6000 ms and power samples older than 2000 ms are omitted. No telemetry is
published before a successful SNTP callback. SDK retries retain original bytes,
UUID and timestamp; broker PUBACK alone does not prove Gateway acceptance.
The installed SDK headers and [Espressif MQTT documentation](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c3/api-reference/protocols/mqtt.html)
were used to check transport behavior.

## 7. Files changed and targeted backups

| File/path | Purpose |
| --- | --- |
| Gateway/config/simugw-pi.service | Request local broker at startup; preserve limits/hardening |
| Node/src/telemetry.cpp, Node/include/telemetry.h | Core sensor MQTT/SNTP module |
| Node/src/main.cpp | Telemetry lifecycle; version 1.3.0 |
| Node/include/secrets.example.h | Safe MQTT configuration template |
| Node/README.md, Node/C3_firmware.md | Accurate configuration and firmware behavior |
| DATN_DEPLOYMENT_REPORT.md | This single consolidated report |
| Pi /opt/simugw | Official root-owned code and fresh native venv |
| Pi /etc/systemd/system/simugw-processing.service | Installed hardened Gateway unit |
| Pi /etc/chrony/conf.d/datn.conf | AP-only NTP binding/access |
| Pi /etc/systemd/system/chrony.service.d/datn-ap.conf | AP initialization before NTP listener |
| Pi /boot/firmware/cmdline.txt | Enable memory controller |
| Pi /etc/mosquitto/passwd | Explicitly authorized node_01-only update |
| Ubuntu /etc/systemd/system/docker.service.d/datn-network-ready.conf | Bounded active-network wait before Docker |

Targeted backups, retained:

- Pi /boot/firmware/cmdline.txt.datn-before-memory-cgroup.
- Pi /etc/mosquitto/passwd.datn-before-node01-update, root:root 600.
- Server/work/deployment-backup/mosquitto-before-network-recreate-20261202.tar,
  2560 bytes, mode 600; created after a graceful broker stop.

Private Node/include/secrets.h remains Git-ignored and mode 600. Its OTA plaintext
was converted to the firmware hash; the temporary upload-password file and Pi OTA
transfer directory were removed after successful USB deployment. No secret values
are included here. SSH host-key verification remains enabled; the deployment key
is protected outside the repository under ~/.ssh.

Initial user files were preserved: Server/compose.override.yaml,
Server/grafana/dashboards/m04.json and docs/GITHUB_REPOSITORY_AUDIT.md. No Git
reset/clean/pull/push, database deletion, volume prune or secret regeneration ran.

## 8. Deployed systemd services

Pi, enabled and active after the approved reboot:

```text
datn-ap-init  hostapd  dnsmasq  mosquitto  datn-wifi-manager
simugw-processing  chrony
```

The existing simugw account is UID 999/GID 985, nologin, password locked. Runtime
retains ProtectSystem=strict, ProtectHome, PrivateTmp, NoNewPrivileges, UMask=0077,
StateDirectory/LogsDirectory, MemoryHigh=96M, MemoryMax=128M and MemorySwapMax=0.
Current sampled cgroup memory: 24764416 bytes; this is an idle observation, not a
capacity benchmark. Pi has 415 MiB usable RAM and approximately 3.4 GiB free disk
at initial audit. Python is 3.13.5 on Debian 13 ARM64.

Ubuntu docker and datn-mqtt-firewall are enabled. Simulation user units
simugw-local/server/processing remain unchanged. No persistent test service was
added; transient observers/recovery timers were stopped or collected.

## 9. Docker containers and state

| Container | Image | Checkpoint state |
| --- | --- | --- |
| datn-server-mosquitto-1 | eclipse-mosquitto:2.0.22 | healthy, both 8884 bindings |
| datn-server-consumer-1 | datn-server:m05-640ceb7 | healthy, mqtt_ready=true |
| datn-server-influxdb-1 | influxdb:2.7.12 | healthy |
| datn-server-grafana-1 | grafana/grafana:11.6.12 | healthy |
| datn-server-influx-setup-1 | datn-server:m05-640ceb7 | exited 0, expected |

Consumer checkpoint (2026-12-02 16:36:17 UTC): **558 delivered, zero pending, zero quarantined**.
Counts continue increasing with real telemetry. Original 330 records were retained;
two identified synthetic controls account for two subsequent rows. All other
post-deployment physical messages are distinct from those controls.

Long-running services retain restart=unless-stopped. The Consumer's actual
30-field registry, validation and storage module hashes match repository source.
No working Consumer/Influx/Grafana image was rebuilt or recreated.

## 10. Endpoints, topics and runtime paths

| Endpoint/path/topic | Role |
| --- | --- |
| Node 192.168.50.142 | DHCP/HTTP diagnostics; may change with lease allocation |
| Pi 127.0.0.1:1883 | Authenticated Gateway read connection |
| Pi 192.168.50.1:1883 | Authenticated Node listener, existing resource limits |
| node/node_01/data | Physical mixed-sensor Node publication |
| node/node_02/data | Existing second identity/topic preserved |
| node/+/data | Gateway subscription, QoS 1 |
| mosquitto:8884 → 192.168.1.165:8884 | Pi verified TLS endpoint |
| gateway/forward | Gateway write / Consumer read, QoS 1 |
| Pi 192.168.50.1 UDP 123 | Isolated Node NTP |
| Ubuntu 127.0.0.1:3000 | Authenticated Grafana |
| InfluxDB:8086 | Docker-internal only |
| /opt/simugw/.venv | Fresh official Pi Python environment |
| /var/lib/simugw/replay.sqlite3 | Shared replay/Outbox SQLite state |
| /var/log/simugw/gateway.jsonl, gateway.summary.json | Runtime evidence and connection/counter state |

Credentials remain in protected /etc/simugw/gateway.env, root:root 600. The public
CA remains readable by simugw at /etc/simugw/server-ca.crt. Pi pi.toml preserves
mosquitto:8884. Live DOCKER-USER rules, in order:

```text
RETURN: ens33, source 192.168.1.240, TCP original destination 192.168.1.165:8884
DROP:   ens33, all other sources, same TCP original destination
```

This rule list was read from the user's privileged command output file. Pi access
works. An independent unauthorized-LAN-host connection test was not performed.

## 11. Physical end-to-end result

Captured physical MQTT source:

```text
UUID: bfa6fe97-88fb-4661-a91b-dca1696101d7
node_01 → node/node_01/data, QoS 1, retain=false
timestamp: 2026-12-02T15:57:49.381Z
Gateway processed_at: 2026-12-02T15:57:49.649Z
temperature_c=27.0100002; humidity_pct=81.2509766; pressure_hpa=1018.42407
aht2x_temperature_c=30.4479599; aht2x_humidity_pct=76.5062332
ina219_load_voltage_v=3.12000012; ina219_current_ma=1.39999998
ina219_power_mw=4.36800003
```

The exact UUID, source timestamp and eight values were returned from Influx through
Grafana. Tags identify node_01 and gw_01 (stored gateway tag b64:Z3dfMDE=).
Serial also records subsequent UUIDs and broker PUBACKs, and Gateway logs record
ACCEPTED/FORWARDED_CONFIRMED. No real schema mismatch was observed.

Grafana datasource thesis-influx is healthy. Provisioned dashboards: iot-thesis
(17 panels), m04-telemetry (28 panels). All M04 queries succeeded; 16 current
stat/history panels returned physical data for the eight available fields. Use
node_01 and a recent time window for the physical demonstration. Gas/Extended
values are not fabricated or zero-filled. Sensor absolute accuracy/calibration
was not established by this data-path test.

## 12. Server outage, durable Outbox and replay

Stopped only Server Mosquitto. After 32 seconds, three real pending rows were
visible in SQLite; another was retained before the Gateway restart. Local MQTT
remained ready. Restarted processing with the Server still unavailable: the new
process loaded all four pending rows and subscribed locally. Restoring Mosquitto
led to zero pending and successful delivery.

All four IDs were found in Influx with exact values and original timestamp /
processed_at preserved:

```text
9c5239d4-fe95-4c56-909a-cfd62b0bb276
25ee7e12-4c0b-4dbb-8495-580dc391e3d4
6fd4561a-ad2b-498a-836f-36967a153c8b
c64c35a1-2ba4-427c-877f-c719f586672e
```

Replayed the last ID while still inside the timestamp window, after processing
had restarted. Gateway logged REPLAY_DETECTED at 2026-12-02T16:01:47.677Z.
Normal pending state returned to zero. This does not claim exactly-once delivery
or eliminate the documented pre-acceptance loss window while processing is down.

## 13. Wi-Fi and offline results

Both saved profiles retain priority 100. STA/AP were observed synchronized on
channel 5. The approved AP interruption was restored early by the existing Wi-Fi
Manager (about two seconds of actual AP downtime), then Node association and MQTT
resumed. Node uptime increased from 477 to 493 seconds without a reset; dnsmasq
and Mosquitto remained active.

Boot logs show automatic CONNECT to Ha Linh and subsequent KEEP. The alternate
orenjikun network was not observed. User then explicitly requested skipping that
test. Its recovery timer and observer were cancelled, manager/AP remained active,
and no profiles, SSIDs, passwords or priorities changed.

Full two-profile failover/hysteresis and sustained no-upstream cold boot are
NOT TESTED. Server-offline operation and the existing AP's reconnection behavior
are verified as described above; these are separate claims.

## 14. Reboot recovery

Two Pi reboots were explicitly approved: memory-controller activation, then a
full production-pipeline test. After the latter, all seven services recovered,
Gateway accepted/forwarded real data with zero pending, and Node uptime continued.
Post-test boot ID: d1dddfb1-092a-430f-b573-d587758345a8. An initial polling command
timed out during shutdown; direct post-boot service/log/data checks established
recovery. Pi's clock corrected through chrony and production forwarding resumed.

Ubuntu was rebooted by the user during USB preparation, exposing the recurring
broker problem. The broker was subsequently recreated and the Docker active-
connection wait installed. **The final Ubuntu reboot test passed.**

## 15. Experimental evidence and verification

Evidence retained locally (ignored runtime artifacts, not additional Markdown reports):

- Gateway/.local/deployment-evidence-20261202.json: outage snapshots, exact Influx
  matches, replay, ACLs, firewall, AP/Pi/Ubuntu reboot observations and final status.
- Gateway/.local/grafana-physical-queries-20261202.json: actual 28-panel query results.
- Node/.pio/deployment-build.log and deployment-usb-upload.log: builds and flash verification.
- Node/.pio/deployment-serial.log: real sensor, NTP, MQTT and PUBACK output.
- Node/.pio/partition-before-usb.bin: original partition table; matched source layout.
- Pi /var/log/simugw/gateway.jsonl and journald: persistent runtime evidence.

```text
Pi Gateway unit suite: 180 passed in 27.84 s
Existing INA219 host tests: 30 passed
Official Pi runtime / Node tool venv pip check: PASS
USB and OTA build: PASS; final compiler warnings: 0
USB flash: PASS; written-image hashes verified; 91.36 s
C3 framework: Arduino-ESP32 3.3.12 / espressif32 8.0.0 / PlatformIO 6.2.0
Firmware binary: 1296016 bytes; OTA slot: 1966080 bytes
Static RAM: 44512 / 327680; program flash: 1255817 / 1966080
Partition table: unchanged layout; NVS 0x9000..0xdfff not written/erased
```

Initial USB reads briefly hit CH340 control-message timeouts; a subsequent read
and the full hash-verified upload succeeded. A temporary Pi source-copy test initially lacked M04 fixtures; the existing
isolated runner with authoritative fixtures passed. A standalone Python symlink
initially produced a broken tool venv; the working Gateway interpreter created
it correctly. PlatformIO's unused Xtensa compiler download was stopped to protect
VM disk; it is optional only in the local cache. The pinned C3 platform/compiler
were preserved. A nonfatal SDK core-dump-partition startup warning was observed;
the existing partition layout was retained and no reset loop occurred.

Synthetic controls retained and explicitly excluded from physical acceptance:

```text
796bf7b4-e4f8-4bde-860d-b94a35aea56b — Server-only node_02 smoke, 14:51:06.408Z
ee9dcf2e-49e1-4e42-9c03-184adcc48e2e — official Gateway Core control, 15:20:37.958Z
```

## 16. Remaining blockers/limits

No unresolved software deployment blocker remains. Final Ubuntu boot evidence:

```text
boot ID: d1dc3842-9bec-458d-a4f6-37d05072486a
nm-online pre-start: 23:29:28 → 23:29:32, exit 0
ens33 IPv4 lease: 23:29:32.588, 192.168.1.165
Docker active: 23:29:35
Mosquitto: healthy, both 8884 bindings retained
Consumer: healthy, mqtt_ready=true, zero pending/quarantined
fresh physical UUID: 5ecce485-3e4c-4a62-bead-448d17b80412
fresh source timestamp: 2026-12-02T16:32:43.021Z
Consumer SQLite quick_check: ok
```

Eight selected evidence UUIDs, including prior controls and all outage snapshots,
were queried successfully after reboot; exact outage values were preserved.
The physical Node's uptime continued, and Pi Outbox returned to zero.

**Limit:** ENS160 remains in initial startup. The [manufacturer datasheet](https://www.sciosense.com/wp-content/uploads/2023/12/ENS160-Datasheet.pdf) identifies
status 2 as the initial first-hour phase; completion is stored persistently only
after 24 hours of continuous operation. The user explicitly requested skipping
further warm-up/status verification; its temporary monitor was stopped. No real
gas measurement is claimed.
No sensor validity check was bypassed. Alternate-profile testing is omitted at the
user's explicit request, rather than presented as a passed requirement.

## 17. Concise operating guide

From /home/shazy/DATN/Server:

```sh
docker compose ps -a
docker compose exec -T consumer python -m server.status
docker compose logs --tail 30 consumer
```

Inspect Pi using the established key and verified host:

```sh
ssh -i ~/.ssh/datn_deploy_ed25519 hikari@192.168.1.240 \
  'systemctl is-active simugw-processing mosquitto hostapd dnsmasq chrony'
ssh -i ~/.ssh/datn_deploy_ed25519 hikari@192.168.1.240 \
  'sudo journalctl -u simugw-processing -n 30 --no-pager'
ssh -i ~/.ssh/datn_deploy_ed25519 hikari@192.168.1.240 \
  'sudo cat /var/log/simugw/gateway.summary.json; chronyc tracking'
```

Correlate summary process_id with systemd MainPID. Check both MQTT readiness
fields, accepted/forwarded counts and Outbox pending. Broker PUBACK is not an
Influx receipt; verify Consumer storage and Grafana queries separately.

Open http://127.0.0.1:3000 with existing protected Grafana credentials. Select
M04, node_01 and a recent window. For Node diagnostics use its DHCP IP from
/var/lib/misc/dnsmasq.leases through the Pi. USB serial is 115200 baud; only one
monitor/uploader should own the port.

Retain all named volumes and complete SQLite state. Use SQLite online backup for
a running database, not a lone file copy that omits WAL. To roll back Gateway
code, stop/drain it first and preserve the newest replay/Outbox DB. Do not reset
state, regenerate credentials or remove volumes to repair connectivity. The
small targeted backups above remain available; do not restore old replay state
over newer accepted messages.

## 18. Minimal future cloud migration

Keep the Compose services and data model. Supply a stable cloud DNS name and
matching TLS certificate; change only the Pi Server endpoint/port/trusted CA as
needed. Transfer existing volumes with consistent backups and preserve identity
and replay state. Keep Influx internal and Grafana private or behind reviewed
HTTPS; restrict MQTT cloud ingress to the intended Gateway path. Adapt/remove
the VMware NetworkManager-specific Docker wait when using a different host
network manager. Repeat actual data, outage and reboot checks. No cloud resources,
new framework, database, discovery layer or commercial-platform feature was added.
