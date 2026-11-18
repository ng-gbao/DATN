# M05 hardware rollout — operator execution only

M04.8–04.9 prepares and rehearses this package in Cloud. **No physical deployment
has been performed.** Execute these phases only after reviewing/merging the
dependent PRs, approving a maintenance window, and securing local recovery access.
Do not start all phases together. Server first, Pi second, physical Node last.

Commands below are entered deliberately by the operator on the named host. The
installer and activation CLI default to a plan; their execution flags are explicit
authorization gates. Never run those execution flags in Cloud. Never delete
volumes, reset databases, clean ignored files, regenerate installed credentials,
replace firewall rules, or disconnect the working wlan0 connection.

## Release identification and package preparation

Use the exact reviewed source checkout. Record its actual SHA, not a copied
historical campaign SHA. Refuse tracked local edits; preserve ignored private files.

```sh
git status --short
git rev-parse HEAD
git diff --exit-code
git diff --cached --exit-code
export RELEASE_SHA="$(git rev-parse HEAD)"
python3.13 -m deploy.m04.release --output ".local/releases/$RELEASE_SHA/source.json"
git archive --format=tar --prefix=DATN/ --output ".local/releases/$RELEASE_SHA/source.tar" HEAD
sha256sum ".local/releases/$RELEASE_SHA/source.tar"
```

The manifest inventories source/tree, contract and template hashes, firmware
version, locked dependency references, required CLIs and CI lookup. Firmware and
image remain UNVERIFIED until separately supplied. Verify all four workflow runs
for this SHA in GitHub (Node, Gateway, Server, Repository Security). Do not proceed
with failed/pending checks. Source archives contain tracked public files only.

Retrieve the successful **Node CI** run for that exact branch SHA; inspect run
metadata before downloading. CI artifacts use empty compile-only credentials and
**must not be flashed as an operator's private build**.

```sh
gh run list --repo ng-gbao/DATN --commit "$RELEASE_SHA" --workflow 'Node CI'
# Set RUN_ID to the successful run just inspected; verify headSha equals RELEASE_SHA.
gh run view "$RUN_ID" --repo ng-gbao/DATN --json headSha,conclusion,url
gh run download "$RUN_ID" --repo ng-gbao/DATN --name node-firmware --dir ".local/releases/$RELEASE_SHA/firmware"
python3.13 -m deploy.m04.release \
  --firmware-directory ".local/releases/$RELEASE_SHA/firmware" \
  --artifact-commit "$RELEASE_SHA" \
  --output ".local/releases/$RELEASE_SHA/ci-firmware.json"
```

The checker requires USB + OTA binaries, matching SHA256SUMS, resolved-package
evidence and each image within the 1,966,080-byte application slot. Inspect the
downloaded `release.json` source_commit against the GitHub head and local SHA.
Do not substitute a different artifact with a similar version string.

## Phase A — Ubuntu VMware Server

### A1. Inspect and back up (before updating code/configuration)

On the **real VM**, identify the existing checkout, project name, .env, secret
references, mount paths and current image ID privately. Set SERVER_DIR and
SERVER_PROJECT to observed values. Do not assume an installed project from the
standalone source default.

```sh
docker version
docker compose version
docker compose ls
cd "$SERVER_DIR"
docker compose -p "$SERVER_PROJECT" config --quiet
docker compose -p "$SERVER_PROJECT" ps --all
docker compose -p "$SERVER_PROJECT" port mosquitto 8883
docker compose -p "$SERVER_PROJECT" images
ss -lnt
ip -br address
ip route
```

Source supports `${MQTT_PORT}:8883`; standalone default is8883, while cohosted
provisioning selects8884. Confirm the **installed host8884 → container TLS8883**
mapping from .env/Compose/port output. Do not silently change a working map.
Confirm VMware bridge/NAT mode, host forwarding, DNS/SAN name and firewall with
the operator. From the Pi, resolve that name and test the same port. Inspect
Docker forwarding/DOCKER-USER/nft policy; published ports may bypass UFW INPUT.
Do not expose Influx8086 or Grafana administration externally to ease testing.

Secure .env, secrets/ and the current code/image identity in an operator-owned
private backup location. The following approved backup stops/restarts only the
selected project; obtain the maintenance window before executing it:

```sh
COMPOSE_PROJECT_NAME="$SERVER_PROJECT" .venv/bin/python -m scripts.backup backup "$NEW_PRIVATE_BACKUP_DIRECTORY"
```

Keep the generated manifest and archives private. Verify their SHA256 hashes;
protect matching host .env/secrets separately. Never run provision.py against an
existing deployment. Missing real secrets/certificates require operator recovery,
not automatic regeneration.

### A2. Build and activate the reviewed Server

Stage the reviewed source in a separate release directory first. Review the
Compose/config/public dashboard diff against the installed checkout. Preserve the
installed .env, secrets, volume names and project name when transferring approved
public code; do not point a new project at live volumes accidentally. Use a
reviewed same-project upgrade, not a new empty database.

```sh
# In the reviewed Server source; IMAGE identifies this exact build.
export IMAGE="datn-server:$RELEASE_SHA"
docker build --tag "$IMAGE" .
docker image inspect "$IMAGE" --format '{{.Id}}'
# From the existing deployment directory after applying the reviewed public diff:
SERVER_IMAGE="$IMAGE" docker compose -p "$SERVER_PROJECT" config --quiet
SERVER_IMAGE="$IMAGE" docker compose -p "$SERVER_PROJECT" up -d --no-build --wait --wait-timeout 180
docker compose -p "$SERVER_PROJECT" ps --all
docker compose -p "$SERVER_PROJECT" exec -T consumer python -m server.health
docker compose -p "$SERVER_PROJECT" exec -T influxdb influx ping
```

Record the image ID/digest with `python3.13 -m deploy.m04.release --image "$IMAGE"`
from the reviewed repository root. Pin the reviewed image in the private installed
environment for later restarts. The inventory records an observed local image ID;
retain the build log/source manifest to establish source-to-image provenance.

Copy acceptance.example.toml privately, resolve observed values, chmod0600, and
reference existing protected password files (no secrets on the command line).

```sh
python3.13 -m deploy.m04.acceptance --config "$PRIVATE_ACCEPTANCE_TOML" --group server --json
openssl s_client -connect "$SERVER_SAN_HOST:8884" -servername "$SERVER_SAN_HOST" \
  -CAfile "$SERVER_CA" -verify_hostname "$SERVER_SAN_HOST" -verify_return_error </dev/null
```

Require TLS chain/hostname, MQTT authentication, consumer readiness, Influx ping,
Grafana health and the provisioned M04 dashboard. Authentication probe sends only
CONNECT/DISCONNECT, never telemetry. Consumer health proves recent readiness;
confirm storage independently in Phase D. Compare a pre-existing historical point
before/after upgrade. Keep administration loopback/internal.

**Rollback A:** stop new producers first. Preserve/drain accepted Extended outbox
messages; keep compatible Server validation while they may still arrive. Restore
the reviewed previous public code/config/image with the **same** volumes. If data
restore is necessary, use scripts.backup restore into an explicitly **new** project
and inspect it privately before any operator-approved cutover. Never overwrite
existing volumes, remove message-ID tags, revert field types or rewrite history.

## Phase B — Raspberry Pi Zero 2W / Debian13

### B1. Baseline, ownership and recovery

Keep a local console/recovery path and the existing working wlan0 connection.
Collect privately, without publishing SSIDs, MACs, IP inventories or credentials:

```sh
python3.13 --version
iw dev
iw phy
iw dev wlan0 link
ip -br address
ip route
nmcli -t -f DEVICE,TYPE,STATE device
ss -lntup
systemctl is-active NetworkManager chrony hostapd dnsmasq mosquitto simugw
systemctl cat chrony
chronyc tracking
chronyc sources -v
```

An experimental AP may already exist. Determine who owns wlan1, its phy/type,
address, hostapd, UDP67, UDP123 and TCP1883 before proceeding. Existing interface
with a wrong phy, subnet or NetworkManager ownership is a conflict, not permission
to delete/recreate it. Reconcile an existing service/config with a reviewed diff
and backup; use one owner per function. The installer refuses differing target
files; activation refuses active legacy hostapd/dnsmasq/mosquitto/simugw units.
Do not blindly install/enable a duplicate stack or automatically stop legacy units.

Verify the phy permits managed+AP with the intended channel combination. With
one shared radio the AP channel must match the **observed** upstream STA channel.
Review regulatory country, fixed router channel and recovery if it changes.
No router password, SSID, address or current channel is supplied by this package.

### B2. Review a new prepared package

```sh
python3.13 deploy/m04/prepare.py --output "$NEW_PREPARED_DIRECTORY"
python3.13 -m deploy.m04.validate --directory "$NEW_PREPARED_DIRECTORY"
```

Privately replace every REPLACE placeholder: AP SSID, lawful country/channel,
trusted reachable site/router NTP source, Server SAN hostname. Preserve the
approved AP subnet192.168.50.0/24 and listener boundaries unless a separate
architecture change is approved. Validate again: static FAILs or unresolved
settings prohibit installation. Radio/physical observations remain UNVERIFIED.

Review these integration points before installation:

- NetworkManager drop-in releases **only wlan1**. Preserve wlan0's active profile.
  Apply a reviewed NetworkManager config reload separately with recovery access;
  never `nmcli device disconnect wlan0`. AP creation checks association, existing
  phy/type/address and unmanaged ownership; it never deletes an interface.
- dnsmasq binds AP only, DHCP-only, .100–.199 leases, no default Internet route/DNS
  forwarding. Confirm no conflicting DHCP daemon and its actual lease file path.
- Existing chrony must include `/etc/chrony/conf.d` and have no conflicting bind
  directive. Merge the trusted source policy; do not add `local stratum`.
  The service drop-in orders AP address creation before the existing NTP daemon.
  There is no second chrony instance. Require Normal leap status + selected source.
- Local broker binds only AP/loopback1883, exact write/read ACL, retain disabled,
  QoS1, persistent bounded storage. Retained values from a previous installation
  require explicit inspection/quarantine, not silent deletion.
- Review the additive nft table against existing input/forward rules. Run the
  real kernel's `sudo nft -c -f "$NEW_PREPARED_DIRECTORY/segmentation.nft"` only
  during M05. Never flush the installed ruleset. An existing datn_node_guard table
  must be reconciled explicitly; startup refuses to replace it.

Create only **missing** users/directories/accounts after operator review. Preserve
the existing `/var/lib/simugw/replay.sqlite3`, WAL, outbox/replay and logs. Back up
SQLite with its online backup API (or while the reviewed Gateway is stopped),
not by copying only the main file while WAL writers run. Use Python3.13 and the
locked Gateway requirements; never replace system Python. The supplied unit uses
`/opt/DATN/Gateway/.venv` and `/opt/DATN/Gateway`; adjust the reviewed unit if the
actual release layout differs.

```sh
# Only in the approved source location; create this venv only if it is absent.
python3.13 -m venv Gateway/.venv
Gateway/.venv/bin/python -m pip install -r Gateway/requirements.lock
Gateway/.venv/bin/python -m pip check
```

The existing private EnvironmentFile must contain GW_LOCAL_MQTT_USERNAME/PASSWORD
and GW_SERVER_MQTT_USERNAME/PASSWORD. Local user is gateway_local; upstream user is
the installed publish-only Gateway account. Keep the trusted public Server CA at
the reviewed path and validate SAN/port8884 from the Pi. Never use a consumer token
or disable verification. `gateway.toml` overlays common.toml, preserving bounds,
profiles and durable paths.

Use protected interactive input (`sudoedit` or mosquitto_passwd without `-b`) for
missing credentials. Never use `mosquitto_passwd -c` on an existing password file.
Keep existing node_01/node_02/gateway_local passwords. Broker password file must
be0600 owned/readable by mosquitto; its public config parent must be traversable.
hostapd.psk stays root-only, using hostapd's documented per-device/wildcard PSK
format. Do not include PSKs/passwords in public templates or release archives.

### B3. Deliberate installation and activation

```sh
# Read-only plan. Review paths, hashes, conflicts and exact plan_sha256.
python3.13 -m deploy.m04.install --directory "$NEW_PREPARED_DIRECTORY"
# M05 operator authorization only, after configuration/state backups:
sudo python3.13 -m deploy.m04.install --directory "$NEW_PREPARED_DIRECTORY" \
  --execute --plan-sha256 "$REVIEWED_PLAN_SHA256" --authorize INSTALL_M05_REVIEWED_FILES
# Separate operator-approved config reload; preserve and recheck wlan0 immediately.
sudo nmcli general reload conf
iw dev wlan0 link
python3.13 -m deploy.m04.activate
# Review installed units and private prerequisites before this second gate:
sudo python3.13 -m deploy.m04.activate --execute \
  --authorize ACTIVATE_M05_WITH_LOCAL_RECOVERY --local-recovery-confirmed \
  --configuration-and-backup-reviewed
```

Activation reloads systemd, enables only DATN units, starts AP → guard → hostapd/
DHCP/broker, restarts existing chrony, then starts Gateway. It does not disconnect
wlan0, replace firewall rules, create credentials or reboot. Partial failure keeps
existing state: inspect logs and reconcile manually, not with a destructive reset.
Gateway startup waits for synchronized chrony; temporary Server outage remains a
durable outbox condition, not permission to erase or freshen messages.

```sh
systemctl status datn-node-ap datn-node-guard datn-hostapd datn-dhcp datn-local-broker simugw-m04
systemctl is-enabled datn-node-ap datn-node-guard datn-hostapd datn-dhcp datn-local-broker simugw-m04
journalctl -u simugw-m04 -u datn-local-broker --since '-10 minutes'
python3.13 -m deploy.m04.acceptance --config "$PRIVATE_ACCEPTANCE_TOML" --group gateway --json
```

**Rollback B:** stop new producers, preserve outbox/replay/WAL and broker
persistence, back up any changed public settings, then restore reviewed prior
code/config under maintenance approval. Stop only the DATN services that were
actually introduced. Do not delete wlan1, reset wlan0, flush nft, remove the guard
silently or overwrite a prior manual AP. Firewall/interface rollback requires a
reviewed local-console plan. Defer actual reboot until Phase E approval.

## Phase C — ESP32-C3

Privately record logical identity ↔ physical board/MAC. Initially the combined
board owns node_01; stop every mock publisher using node_01 **before** enabling
physical MQTT. Confirm node_02's gas profile remains unchanged. Never mix mock and
real traffic under one identity.

Review the existing ignored Node/include/secrets.h; do not overwrite it from the
example. Configure AP Wi-Fi credentials, matching logical MQTT username/password,
Gateway AP host192.168.50.1/port1883, Pi-local NTP192.168.50.1, and existing OTA
password/hash privately. Verify shunt0.1Ω, voltage/current ranges and actual
sensor wiring/calibration. INA219 measures the peripheral rail, not whole-board
power. Use a trusted workstation; private firmware binaries contain credentials.

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r Node/requirements-build.txt
cd Node
../.venv/bin/pio run -e usb
../.venv/bin/pio run -e ota
sha256sum .pio/build/usb/firmware.bin .pio/build/ota/firmware.bin > .pio/firmware-SHA256SUMS
../.venv/bin/pio pkg list -e usb > .pio/resolved-packages.txt
cd ..
python3.13 -m deploy.m04.release --firmware-directory Node/.pio \
  --artifact-commit "$RELEASE_SHA" --output ".local/releases/$RELEASE_SHA/private-build.json"
```

Private edits to the ignored header do not change the public source SHA; retain
the binary hash, package inventory and build receipt privately. Never upload the
private binary/config. Confirm build RAM/flash output and OTA slot size.

With explicit operator flashing authorization and a known physical serial port:

```sh
cd Node
../.venv/bin/pio run -e usb -t upload --upload-port "$REVIEWED_SERIAL_PORT"
```

For a separately approved OTA, first confirm the target's DHCP address and
`/stats` chip_model, firmware, ota_enabled and next_ota_slot_size. Read
ESP32_OTA_PASSWORD into the workstation environment privately, without shell
history/echo, and set ESP32_OTA_HOST to the observed DHCP/mDNS endpoint. Then run
`../.venv/bin/pio run -e ota -t upload`. The existing upload command verifies the
password hash, C3 identity and available slot; it must not be bypassed. Clear the
private environment afterward. Never flash from Cloud.

If OTA fails, retain the previous boot slot, use local USB/bootloader recovery
according to [firmware guide](../../Node/C3_firmware.md), and reflash the saved
known-good private image/config. Do not erase NVS/flash as a first recovery step.

Verify HTTP `/stats`, serial Wi-Fi/HTTP logs, sensor availability and values, OLED,
sensor scheduling and OTA responsiveness. `/stats` currently exposes firmware1.2.0
and sensors/power, **not** MQTT/time counters or binary/source digest. The CLI
reports those observations UNVERIFIED; corroborate MQTT/UTC through serial,
broker/Gateway logs and stored event times. Do not infer them from HTTP health.

## Phase D — Physical end-to-end and recovery

Use real telemetry. Privately capture one accepted UUIDv4, device_id and original
UTC source timestamp from Gateway evidence. Run on the respective hosts:

```sh
python3.13 -m deploy.m04.acceptance --config "$PRIVATE_ACCEPTANCE_TOML" --group node --json
python3.13 -m deploy.m04.acceptance --config "$PRIVATE_ACCEPTANCE_TOML" --group e2e \
  --device node_01 --message-id "$OBSERVED_UUID" --timestamp "$OBSERVED_UTC" --json
```

The tool is read-only and sends no telemetry. It reports PASS, FAIL, UNVERIFIED or
NOT_APPLICABLE; exit0 means all requested observations PASS, exit1 includes FAIL,
exit2 means incomplete visibility. There is no implicit synthetic test identity.
Remote-host log/Compose visibility stays UNVERIFIED: collect separate sanitized
reports, or securely inspect a bounded private Gateway evidence copy on the
Server. Do not publish raw logs, passwords, private network inventories or tokens.

Distinguish these boundaries explicitly:

1. Node PUBACK: local broker accepted the transport publication; Gateway may not
   yet have committed it (automatic ACK/clean-session ingress has a loss window).
2. Gateway ACCEPTED: replay claim + immutable outbox committed durably.
3. Gateway FORWARDED_CONFIRMED: upstream broker PUBACK, not database success.
4. Server ACCEPTED: inbox committed before acknowledging MQTT.
5. Server STORED + matching Influx point: actual storage success.

Require the same source UUID/time, correct device/Gateway tags, source metadata,
registry integer/float types and a successful Grafana query. Inspect same-source-time
distinct UUIDs and duplicate retries without inventing new timestamps/IDs. Empty
sensor values remain missing, never zero-filled. Sensor status is not network health.

After an approved maintenance window and backups, interrupt **only** the upstream
Server connection; accept a few bounded real messages, record immutable outbox
bytes, terminate/restart Gateway, then restore connectivity. Require the same rows
to drain without Node retransmission or modified IDs/time; compare Influx points
and duplicate counts. Never reset a queue to clear a failure. Verify Node no-time
cold boot suppresses publishing and later trusted NTP recovery resumes fresh data.

## Phase E — Physical acceptance and evidence

| Component | Required physical PASS evidence |
| --- | --- |
| Server | Exact source/image/CI identity; existing historical point survives; TLS SAN/chain and correct8884→8883 map; correct auth/ACL; ready consumer; Influx and Grafana query |
| Pi network | wlan0 remains working; wlan1 correct phy/type/subnet; allowed same-radio channel combination; actual DHCP lease; no conflicting service; reviewed firewall packet tests |
| Pi time/services | Trusted chrony synchronization, Node receives Pi NTP; no-time behavior; required units active/enabled; logs and durable state preserved |
| Node | Correct physical/logical identity, private build hash/USB recovery, slots fit, real sensor/INA219 calibration and scheduling, HTTP/OLED/OTA responsive, verified UTC/MQTT behavior |
| End-to-end | Same observed device/UUID/source time accepted→forwarded→inbox→Influx; numeric types correct; Grafana query; outage/restart recovery and case-insensitive dedup |
| Reboot | Separately authorized real reboot preserves STA, AP/services, time recovery, outbox/inbox and historical data; no automatic reboot in these tools |

Any FAIL blocks hardware acceptance. UNVERIFIED is missing evidence, never PASS.
Collect sanitized CLI reports, relevant bounded service/serial logs privately,
source/image/build hashes, clock offsets, lease/association observations and
measured physical recovery times. Label Cloud results separately from hardware.
M05 completes only after the operator records and reviews all physical criteria.
