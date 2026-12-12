# M04.5 deployment preparation — no hardware execution

These are reviewable templates, not an installer. The task never invokes service
installation, enables interfaces, deploys firmware, changes VMware or regenerates
installed credentials. All physical acceptance remains pending.

## Inspect, prepare, review, then execute separately

1. On the intended machine, run `python3 deploy/m04/preflight.py --role gateway
   --output .local/reports/pi-preflight.json` (or `--role server`). This executes
   read-only commands and preserves bounded private evidence; missing tools or
   nonzero results are UNVERIFIED, never a readiness PASS. Do not commit reports.
2. Run `python3 deploy/m04/prepare.py --output .local/prepared/m04-001`. Existing
   paths and symlinked destinations are refused. Only public templates/checksums
   are copied; no secret or system file is created. Review all REPLACE placeholders.
3. Capture existing configuration, service ownership, routing/firewall rules,
   network state and software revisions privately. Verify SSH/local-console recovery
   before any separately authorized installation. Never overwrite existing NetworkManager,
   DHCP, chrony or broker configurations without a reviewed diff/rollback copy.
4. Actual installation/startup requires a deliberate operator action on hardware.
   Do not run `create-ap.sh --execute` or install the service units in Cloud.

## AP+STA topology and recovery

The single Pi Zero 2W radio supplies wlan0 (upstream STA) and virtual wlan1 (Node
AP), with 192.168.50.1/24 on wlan1. Verify `iw phy` permits managed+AP simultaneously
and exactly the intended channel combination. The radio usually supports only
one channel; set hostapd to the actual upstream router's fixed channel, respecting
country/regulatory restrictions. Never guess or change the user's router channel.

Preserve the working wlan0 NetworkManager connection and its Wi-Fi secrets.
Merge the reviewed unmanaged-wlan1 stanza into a separate NetworkManager drop-in;
do not disconnect wlan0 to apply it remotely without recovery access. The AP
oneshot verifies an existing wlan1's phy/type and addresses before reusing it;
it creates only a missing AP interface and refuses to overwrite other addresses.
It never deletes interfaces. Install the reviewed oneshot before hostapd, DHCP,
local broker and Gateway units; merely copying files enables nothing.

On an upstream channel change, AP failure or interface loss: preserve logs and
current `iw dev`/`iw dev wlan0 link`; stop only the reviewed DATN AP-facing services,
reconfirm hardware channel combinations, update the prepared hostapd channel
through a reviewed config change, and restart AP → hostapd → DHCP → broker →
Gateway. Do not delete wlan1 blindly or reset wlan0. An existing conflicting
interface/address requires operator diagnosis. Validate persistence across a
later explicitly authorized reboot, not during this campaign.

Dnsmasq binds only wlan1/192.168.50.1, serves .100–.199 leases, and advertises the
Pi NTP address. DNS forwarding/default Internet routing are intentionally absent.
Node-to-Gateway MQTT and NTP need no NAT. Confirm DHCP leases, 192.168.50.x Node
address, ping and local listener access. Review the supplied nftables additive
segmentation table against existing policy: it denies forwarding Node→STA and
new STA→Node traffic, and limits AP access to DHCP/NTP/MQTT/mDNS/ICMP. Do not flush
the installed ruleset. nft syntax/privileged packet flow must be tested on the
actual kernel before enabling it. Keep management SSH on the reviewed upstream
interface; preserve Gateway-to-Node HTTP/OTA through established responses.

## Broker and UTC

The local Mosquitto template binds only 192.168.50.1:1883 and loopback:1883, never
all interfaces or upstream wlan0. Preserve existing per-device secrets. Separately
provision only missing registered accounts through protected input; username equals
logical ID, exact write-only topic ACL, gateway_local read-only node/+/data. No
anonymous fallback. Use Mosquitto 2.0+ with `retain_available false`, max QoS1 and
bounded buffers. Processor admission independently rejects QoS0 and retained
stored deliveries, since live retained publications can hide the flag.

The reviewed broker service runs as mosquitto, with its own StateDirectory.
Give that user read access to the protected password file (0600 owned by
mosquitto); do not make its private config parent inaccessible to the service.
Hostapd's separate PSK file remains root-only. Never commit either file.

Merge the chrony stanza into the Pi's existing time configuration. Choose a
reachable trusted router/site NTP source over wlan0. `chronyc tracking` must show
synchronization and `chronyc sources -v` a selected source before publishing.
Chrony serves valid time only to 192.168.50.0/24; no `local stratum` fallback is
allowed, because unsynchronized Pi wall time must not become a fake valid UTC
source. The Pi may lack a battery-backed clock. With upstream time failure,
chrony eventually loses synchronization; Nodes suppress new snapshots after
their one-hour trust budget. Test cold boot with no time source and recovery.
Node secrets configure NODE_NTP_SERVER=192.168.50.1; Internet NTP is not required.

## Server-first rollout and TLS mapping

1. Back up matching software/configuration and durable state using an approved
   maintenance procedure. Preserve every volume, replay/outbox row, inbox key,
   historical point and credential; this package never resets them.
2. Deploy qualified Server validation/per-field writer and dashboards first.
   Verify image includes runtime definitions, Influx health, consumer readiness,
   scoped datasource access and actual test point/query. Confirm the current
   VMware mapping: DATN host TCP **8884** → broker/container TLS **8883**. The
   standalone 8883 example is not a reason to silently change the installed map.
3. Review VM bind address, bridge/NAT forwarding and host/network firewall with
   the operator. Permit only the Gateway source. Docker published ports can bypass
   ordinary UFW INPUT rules; inspect DOCKER-USER/nft forwarding policy. This task
   neither changes nor assumes a physical VMware mode.
4. Install only the trusted public Server CA on the Pi. Verify `openssl s_client
   -connect SERVER_SAN_HOST:8884 -servername SERVER_SAN_HOST -CAfile server-ca.crt
   -verify_hostname SERVER_SAN_HOST -verify_return_error` succeeds. Check DNS/SAN,
   full chain and clock. A reachability test alone is not TLS identity validation.
5. Deploy Gateway source/schema together using a Python3.13 venv and its existing
   config layering. The supplied profile preserves source topics and forward
   `gateway/forward`, TLS verification, original UUID/time and SQLite state.
   Preserve GW_LOCAL_MQTT_* and GW_SERVER_MQTT_* secrets in the protected existing
   EnvironmentFile. Server account is the installed publish-only Gateway account;
   do not substitute the consumer/read token. Review user/path ownership in units.
6. Start AP/network/time/broker services, then Gateway. Check SUBACK readiness,
   bounded queue/storage counters and logs. Simulate a short, approved upstream
   disconnect on deployment hardware only after preserving state: newly accepted
   rows remain in the outbox and drain after reconnection without freshening IDs
   or timestamps. Server must deduplicate uncertain repeated delivery.
7. Only after backend and UTC qualification, hand node_01 from mock to the real
   ESP32-C3. Stop the mock first; never mix real and simulated sources under one
   logical ID. Build/review the private firmware configuration separately and
   deploy via the existing authorized USB/OTA recovery procedure.

## Rollback and troubleshooting

Stop the new producer first. Keep the upgraded Server able to consume queued
Extended messages until pending rows drain or an operator approves recovery.
Restore only reviewed code/config versions; never erase queues, delete volumes,
rewrite history or revert storage field types. Keep the old firmware/recovery
image and a private config backup. Do not automatically downgrade backend support
while a Gateway can still emit the newly registered fields.

- No DHCP: check wlan1 ownership/address, hostapd association and dnsmasq bindings;
  do not replace wlan0 credentials.
- AP disappears: inspect phy combination/channel/regulatory limits and retained
  oneshot logs; use the recovery sequence above.
- No MQTT: verify registered account/topic, listener bind, AP firewall and broker
  retained policy. A Node PUBACK is not durable Gateway acceptance.
- No time: verify chrony source/offset and UDP123 from Node subnet. Do not bypass
  the firmware's UTC gate or synthesize current timestamps on old samples.
- TLS failure: check mapping8884, CA/SAN/clock and credentials; never disable checks.
- Outbox/backlog: inspect pending bytes, retry reasons and server health; preserve
  committed payload bytes and persistent replay/inbox keys.

Software qualification: `python3 -m unittest discover -s tools -p 'test_*.py'`;
`python3 deploy/m04/prepare.py --output NEW_DIRECTORY`; shell syntax is tested.
Physical radio, DHCP, chrony serving, privileged firewall rules, startup ordering,
reboot persistence and VMware connectivity remain hardware acceptance items.

## M04.8–04.9 operator package

The [M05 rollout runbook](../../docs/deployment/M05_HARDWARE_ROLLOUT.md) gives the
Server → Pi → ESP32 sequence, private configuration, backups and rollback.
`python3.13 -m deploy.m04.validate` validates a prepared public package;
`python3.13 -m deploy.m04.install --directory NEW_PREPARED_DIRECTORY` prints a
no-overwrite installation plan. `python3.13 -m deploy.m04.activate` prints the
separately gated activation commands. Execution is reserved for operator-approved
M05 on hardware; neither tool installs or starts anything by default.

Copy [acceptance.example.toml](acceptance.example.toml) privately and resolve the
actual host's paths/endpoints. `python3.13 -m deploy.m04.acceptance --config PATH
--group server --group gateway --group node --json` performs only read-only probes.
Choose groups independently; unavailable remote evidence remains UNVERIFIED.
End-to-end checks take a real observed UUID/device/time; no telemetry is published.
Reports contain statuses/guidance, not raw private configuration or credentials.

`python3.13 -m deploy.m04.release` inventories the actual clean source, contract
and public template hashes. Optional firmware/checksum/provenance and image
arguments add observed artifact identities; missing evidence stays UNVERIFIED.
Node CI uploads a source/firmware manifest with both compile-only firmware images.
The installer refuses existing differing files, so manual experimental APs must
be reconciled first. Activation also refuses active legacy service owners.


For the native services used by the verified physical baseline, see the
[tracked Pi deployment files](../../Gateway/docs/DEPLOY_PI.md#verified-native-wi-fi-and-ap-files).
Review that native layout before considering the alternate M04 preparation
package. Historical references to the one-hour Node time budget apply to the
M04 reference publisher. Firmware 1.3.0 uses the
[verified native telemetry path](../../Node/C3_firmware.md#mqtt-telemetry-and-isolated-network-time).
