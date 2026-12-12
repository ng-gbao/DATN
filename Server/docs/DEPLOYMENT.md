# Ubuntu single-host deployment

Use Ubuntu 24.04 LTS on x86-64/ARM64 with Docker Engine and Compose v2. Start with
2 vCPUs, 4 GiB RAM and 20 GiB free disk for this small thesis workload; monitor
actual usage before sizing a real installation. The Server does not run on the
Pi Zero 2W. The Pi only needs the existing Gateway client and trusted CA.

For co-hosted development select `scripts/provision.py --deployment cohosted`
(MQTT TLS 8884, preserving the mock TLS broker on 8883). The default standalone
profile remains loopback 8883 when selected with `-f compose.yaml`. The tracked
override adds loopback 8884 for the verified VMware layout. See [deployment modes](../../docs/DEPLOYMENT_MODES.md)
for explicit Pi LAN/certificate/firewall steps; no template exposes the LAN automatically.

## Clean clone

Install Git, OpenSSL, Python 3 and Docker following the
[official Docker Ubuntu guide](https://docs.docker.com/engine/install/ubuntu/),
including the Compose plugin. Use a user authorized to access Docker; Docker
group membership grants root-equivalent host access. Then:

```sh
git clone https://github.com/ng-gbao/DATN.git DATN
cd DATN/Server
python3 scripts/provision.py --broker-dns mqtt.thesis.example
docker compose -f compose.yaml config --quiet
docker compose -f compose.yaml up -d --build --wait --wait-timeout 180
docker compose -f compose.yaml ps -a
```

The hostname above is an example; use a DNS name you control or resolve privately.
Host provisioning needs Python 3.10+ stdlib; the consumer always runs Python
3.13.9 in its container. Host tests need Python 3.13. `influx-setup` should exit
with code 0, and the four long-running services should become healthy. It creates
scoped service tokens automatically without changing stored telemetry.

Open http://localhost:3000 and sign in as `admin` using the generated value in
`secrets/grafana_password`. Do not paste credentials into shell history, tickets
or screenshots. Grafana is persistent and its admin password initializes only on
first use; changing the secret file does not reset an existing Grafana account.
Use Grafana's account controls for password rotation. For remote private access:

```sh
ssh -L 3000:127.0.0.1:3000 your-user@your-vm
```

Then browse to localhost:3000 on the SSH client. InfluxDB has no host port.
Public HTTPS hosting is intentionally not configured; add a reviewed TLS reverse
proxy or private VPN before considering broader Grafana access.

## Remote Gateway and VMware networking

Use bridged VM networking on a trusted LAN, a DHCP reservation/static VM address,
and synchronize Gateway/VM clocks using NTP. If VMware NAT is required, configure
an explicit host-to-VM TCP 8883 forward and an appropriate host firewall rule;
use the externally reachable DNS name in the broker certificate SAN.

Set `.env` `MQTT_BIND_ADDRESS` to the VM LAN address and `MQTT_PORT=8883`.
`MQTT_HOST=mosquitto` remains the internal consumer hostname. Recreate the broker
with `docker compose up -d --wait`. On the Pi, resolve the certificate's DNS name
to the VM address, install only `secrets/ca.crt`, and securely supply username
`gateway` and the generated `secrets/gateway_password` through the environment
variables configured by the existing Gateway's `server_mqtt.username_env` and
`password_env`. Configure its existing Server connection for that host, TCP
8883, configured CA trust, MQTT 3.1.1, topic `gateway/forward`, QoS1, retain false.
Do not copy the broker/CA private key, admin token or consumer credentials to it.

Allow only the Gateway's source address through the host/network firewall.
Docker-published ports can bypass ordinary UFW INPUT rules; use Docker's
`DOCKER-USER` chain (iptables backend) or the site's equivalent forwarding policy.
For example, after replacing the documentation-only interface/address below:

```sh
VM_IF=ens33
GATEWAY_IP=192.0.2.42
sudo iptables -I DOCKER-USER 1 -i "$VM_IF" -p tcp -m conntrack --ctorigdstport 8883 -j DROP
sudo iptables -I DOCKER-USER 1 -i "$VM_IF" -p tcp -s "$GATEWAY_IP" -m conntrack --ctorigdstport 8883 -j ACCEPT
```

Review these examples against existing firewall policy and persist approved rules
using the host's normal firewall tooling. For Docker's nftables backend use its
documented forwarding rules instead. These examples have not been applied to a
real VM. Test reachability from the actual Pi and refusal from another host;
never resolve a certificate mismatch by disabling verification.

## Stable project and workspace moves

`compose.yaml` fixes the project name to `datn-server`; run Compose from `Server/`.
For this VMware installation the directory is `/home/shazy/DATN/Server`. Relative
bind mounts and secret paths resolve there. `-p` or `COMPOSE_PROJECT_NAME` may
override the name only for deliberately isolated test/restore projects. Verify
`docker compose config --format json` before an upgrade. Never use project
`server` for the existing deployment. Preserve all named volumes and `.env`/secrets.
After moving a checkout, running containers retain their previous bind sources;
back up first, inspect mounts, then recreate affected containers using the same
project and volumes. `docker compose restart` does not change mount sources.
See [the migration report](../../docs/MONOREPO_MIGRATION.md) for this host.

## Secrets and upgrades

All generated secrets live in ignored `secrets/` (0700 directory). File-secret
mounts need read permission for container service users; host directory access
protects them from other host users. The broker copies its private material to
0600 files. The consumer sees only its write token, and Grafana only its read
token. Keep the bootstrap token for setup/recovery; do not put it in dashboards.

After deliberately revoking a service authorization with supported Influx tools,
rerun `docker compose run --rm --no-deps influx-setup`, then restart the consumer
and Grafana so they reload their replaced scoped tokens. Repeated setup without
revocation reuses the existing exact permission scopes.

The generated one-year certificates are for development. For an installed system,
replace `broker.crt`, `broker.key` and `ca.crt` with the organization's reviewed
certificate chain/private key and trusted CA, with correct serverAuth/SANs,
minimum TLS1.2, and expiry monitoring. Transfer secrets over SSH or a secret
manager, protect backups, and distribute CA trust before certificate rotation.
Restart/recreate affected services after changing certificate files.

For an existing core-only installation, first back up its volumes and secrets.
Add only the missing `grafana_password` secret (random, long, mode 0444 under the
0700 secrets directory), retain every existing password/token, and add the new
non-secret settings from `.env.example` if needed. Provisioning intentionally
refuses to overwrite existing secrets. `docker compose up -d --build --wait`
creates the new token/Grafana volumes and initializes the scoped tokens against
the existing Influx database. Do not run `down -v` to upgrade.

## Capacity, retention and operations

```sh
docker compose ps -a
docker compose logs --tail 100 consumer influx-setup grafana mosquitto
docker compose exec consumer python -m server.status
docker stats --no-stream
df -h
docker system df
```

Consumer readiness means a current loop heartbeat plus successful QoS1 SUBACK.
It continues accepting to SQLite during database outages; readiness is not a
database durability signal. `STORED` means Influx HTTP204. The status snapshot
contains persistent pending/delivered/quarantined counts, process reject/retry
counts and last write time; check its age, since a stopped process leaves an old
snapshot. Docker health is separately checked by Compose. Docker restart policies
restart exited processes, not merely unhealthy containers.

Defaults: 10,000 pending consumer rows; 64 MiB minimum free disk; broker queue
10,000 per client and 64 MiB message memory; 10 MiB ×3 logs per container. CPU,
memory and PID limits are in Compose. When the inbox reserve/capacity is reached,
the consumer exits without ACKing new data and reconnects after restart. Existing
duplicate keys remain ACKable even when full. Broker queues are finite; exceeding
them can lose messages. Alert on pending growth/retry errors/disk pressure before
limits are reached. These safeguards do not promise unlimited outage buffering.

Influx defaults to infinite retention, and delivered SQLite keys/lines never
expire. Thus total disk usage and UUID tag cardinality grow with accepted data.
Choose bucket retention for the thesis data policy, monitor volume sizes and
archive data; keep replay keys at least as long as retained data and delayed
delivery/recovery windows. Changing `INFLUX_RETENTION` initializes only new buckets;
update an existing bucket with the supported Influx tooling. No automatic replay
key deletion is provided. Quarantined rows (`delivered=-1`) remain for operator
inspection/retry; correct the database issue before resetting them to 0.

## Offline backup and restore

Use a maintenance window. Pause Gateway publishing, drain pending rows, then:

```sh
python3 -m scripts.backup backup /secure/backup/location/run-001
```

The script validates volumes, stops services, archives **all seven named volumes**
(including SQLite WAL, Influx, Grafana and scoped tokens), writes SHA256 checksums,
then starts only the services previously running. Verify health afterward.
Backups are mode 0600 under a 0700 directory and contain sensitive data/tokens.
Encrypt and copy them off-host using approved tooling. Secure a separate matching
copy of `.env`, the complete `secrets/` directory (including CA material and Gateway
password), source revision and any firewall/VM configuration. The volume script
does not back up host secrets. Never put backup archives in Git.

Restore first into a **new** Compose project with matching source/images and host
secrets, keeping publisher traffic paused:

```sh
python3 -m scripts.backup restore /secure/backup/location/run-001 --project thesis-restored
MQTT_PORT=18883 GRAFANA_PORT=3001 docker compose -p thesis-restored up -d --no-build --wait
```

The restore validates checksums and refuses existing containers or volumes. It
does not overwrite the source deployment or automatically publish restored
services. Inspect Influx points, Grafana dashboards and SQLite replay state on
the alternate ports before a deliberate cutover. Never run two consumers against
one shared SQLite volume. Keep the original offline deployment/backups until the
restore is accepted. Automated tests exercise this complete restore path with
mock data, including Grafana persistence and duplicate replay after restore.

## Troubleshooting

| Symptom | Check/action |
| --- | --- |
| TLS/hostname failure | Verify SAN, host resolution, CA chain, certificate expiry and system clock; keep verification enabled. |
| Broker auth/ACL refusal | Gateway uses publish account, consumer uses separate read account; topic must exactly match. |
| Setup job fails | Check bootstrap token matches initialized database and configured org/bucket exist; preserve volumes/secrets. |
| Grafana has no data | Send current mock data, choose correct UTC event-time window; check datasource health and consumer STORED logs. |
| Missing field | Optional readings remain absent; stats may show an earlier available reading within the selected window. |
| Pending rows grow | Check Influx health/token, free disk, retry logs and capacity. |
| Quarantined row | Influx permanent rejection, including out-of-range timestamp; inspect offline copy and correct storage issue. |
| Container unhealthy | Inspect logs and health output; restart policies do not repair arbitrary unhealthy processes automatically. |


## Verified VMware startup ordering

The hardware baseline uses a host-specific Docker drop-in that waits up to
60 seconds for an active NetworkManager connection. Its reviewed source is
[docker-network-ready.conf](../../deploy/m04/docker-network-ready.conf).
The existing native destination is
`/etc/systemd/system/docker.service.d/datn-network-ready.conf`. This applies
only to the verified NetworkManager-managed VMware layout. The LAN bind
address, matching TLS name, cohosted port, firewall restrictions, and private
environment still require operator review on the intended host.
