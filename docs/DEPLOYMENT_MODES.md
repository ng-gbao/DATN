# MQTT deployment modes

Repository: `https://github.com/ng-gbao/DATN.git`. Run component commands from
`Gateway/` or `Server/`. This document describes configuration; no LAN exposure
or physical deployment is performed by the maintenance task.

| Endpoint | Co-hosted VMware | Pi Gateway → VMware Server |
| --- | --- | --- |
| Gateway Local Node MQTT | 127.0.0.1:1883 | Pi local broker; a reviewed node-facing listener is needed for physical ESP32s |
| Optional mock TLS broker | 127.0.0.1:8883 | Development only; not the production upstream |
| DATN TLS host listener | 127.0.0.1:8884 | Deliberately selected VM LAN address/DNS and published port, usually 8883 or existing 8884 |
| Container Mosquitto/consumer | mosquitto:8883 | mosquitto:8883; unchanged by host-port selection |
| Grafana | 127.0.0.1:3000 | Keep private/loopback; SSH tunnel or reviewed private access |

## A. Fresh co-hosted VM

Keep the existing deployment's `.env`, secrets, CA, state and volumes unchanged.
The following initialization applies only to a **new checkout with no runtime**:

```sh
git clone https://github.com/ng-gbao/DATN.git
cd DATN/Server
python3 scripts/provision.py --deployment cohosted
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 180
cd ../Gateway
bash scripts/bootstrap.sh
```

Server provisioning selects [.env.cohosted.example](../Server/.env.cohosted.example),
publishing TLS on **127.0.0.1:8884**. The default standalone `.env.example` uses
8883 and must not be used alongside the mock broker on that same host port.
Compose's project remains `datn-server`. Neither template publishes to the LAN.

Bootstrap generates independent protected mock credentials and config under
`Gateway/.local/runtime/`. It does not start installed user services. Before
starting processing with the DATN profile:

1. Install the Server's **public** `Server/secrets/ca.crt` as
   `Gateway/.local/runtime/datn-server-ca.crt`.
2. Create a new mode-0600 `.local/runtime/datn-server.env` from
   [datn-server.env.example](../Gateway/config/datn-server.env.example). Supply
   the existing Server `gateway` account/password by a secure local transfer.
   Never paste the password into command arguments, Git or a report. The blank
   example password deliberately fails authentication.
3. Install base user units from Gateway with `scripts/install-user-services.py`,
   then a `simugw-processing.service.d/20-datn-server.conf` drop-in:

   ```ini
   [Service]
   EnvironmentFile=/home/shazy/DATN/Gateway/.local/runtime/datn-server.env
   ExecStart=
   ExecStart=/home/shazy/DATN/Gateway/scripts/run.sh --config config/datn-server.toml
   ```

   Replace this documented checkout path if installed elsewhere. Reload/start
   project services deliberately only after reviewing ownership and occupied
   ports. The existing VM already has this profile; do not reinstall its units.
4. Verify local subscription and upstream TLS readiness using the current process
   summary, then a separately scheduled bounded message test with Influx queries.

The public DATN profile selects 127.0.0.1:8884, its matching CA and DATN credential
variable names. Mock credentials remain separate and the mock TLS broker keeps
8883. Use `ss -ltn` and `docker compose ps` before first start; do not stop an
unrelated listener to resolve a conflict.

## B. Physical Pi Zero 2W → VMware

This is a Milestone 04 deployment plan, **not hardware verification**.

- Use bridged VMware networking on a trusted LAN, or deliberately configured NAT
  forwarding. The Pi needs a reachable VM LAN address/DNS; its own 127.0.0.1 is
  the Pi and cannot address the VM. Reserve addresses and synchronize clocks.
- Server provisioning defaults to loopback on 8883. Before any LAN binding,
  arrange a broker certificate whose SAN includes the exact reachable server
  DNS/IP. The fresh provisioning `--broker-dns` option supports a DNS SAN; an
  installed certificate must be reviewed/issued separately rather than blindly
  regenerating existing credentials.
- An administrator must deliberately set `MQTT_BIND_ADDRESS` in the Server's
  protected `.env` to the intended VM LAN interface address and choose
  `MQTT_PORT`. Keep existing 8884 if appropriate; the internal container port
  and consumer `MQTT_PORT=8883` stay unchanged. Recreating the broker for a new
  published binding is a later reviewed deployment operation, not a cleanup step.
- Restrict that published TCP port to the Gateway source/network with the host's
  supported Docker forwarding firewall policy. Review VMware NAT/bridging and
  the Docker DOCKER-USER/equivalent chain; ordinary UFW INPUT rules alone may not
  constrain Docker-published traffic. Do not expose InfluxDB or Grafana publicly.
- On Pi, set `Gateway/config/pi.toml` `server_mqtt.host` to that DNS/IP and `port`
  to the **host-published** port. Install only the trusted public CA at
  `/etc/simugw/server-ca.crt`, readable by the simugw service account (for
  example root:simugw 0640 with a traversable root:simugw 0750 directory; the
  public certificate may also be 0644). Keep `tls_enabled=true`, chain validation and
  hostname/IP verification enabled; no insecure fallback.
- Securely fill [gateway.env.example](../Gateway/config/gateway.env.example)
  into `/etc/simugw/gateway.env` (root-owned 0600). Use the Server's publish-only
  `gateway` account, plus a separate local read-only Gateway identity. Never copy
  Server private keys, bootstrap tokens or consumer credentials to Pi.
- Follow [the Pi deployment guide](../Gateway/docs/DEPLOY_PI.md) for the native
  Python environment, systemd account, local broker ACL/listener, replay/outbox
  state, resource budgets, backup and bounded hardware evaluation.

Source configuration is TOML common → profile override → named credential
environment variables. Server Compose resolves its own directory's `.env`;
explicit shell variables or `-p`/`COMPOSE_PROJECT_NAME` can override settings.
Always inspect resolved project/ports before operations; CI uses deliberate
isolated overrides and never production profiles or credentials.
