# DATN · ESP32-C3 environmental telemetry
[Experimental results and verification](results/)

An ESP32-C3 publishes sensor readings over Wi-Fi to a Raspberry Pi Zero 2 W.
The Pi validates local MQTT messages, checks for replays and queues accepted
records in a durable SQLite outbox. It forwards over MQTT with TLS to Ubuntu,
where Mosquitto feeds a Python consumer, InfluxDB stores readings and Grafana
displays them.

## Demo on the installed system

Power the Pi and the configured node. On the Pi check the network, time,
broker and processing services, then inspect recent processing activity.

```sh
systemctl is-active simugw-processing mosquitto hostapd dnsmasq chrony
sudo journalctl -u simugw-processing -n 30 --no-pager
```

On Ubuntu run the following from the repository root. Keep existing volumes,
credentials and service configuration. For a stopped, previously created
stack run `docker compose start` inside Server first.

```sh
cd Server
docker compose ps
docker compose exec -T consumer python -m server.status
wget -qO- http://127.0.0.1:3000/api/health
```

1. Look for active Pi services, four healthy containers, Grafana database
   status OK and `mqtt_ready` true. Investigate rising pending or quarantined
   counts with `docker compose logs --tail 30 consumer`.
2. Open [local Grafana](http://127.0.0.1:3000), sign in with the installed
   account and find the M04 telemetry dashboard (UID `m04-telemetry`).
   Select the last five minutes and refresh. Use the node’s local GET `/stats` endpoint to match its identity and a
   recent sensor value to the physical device.
3. Repeat the status command after another reporting interval. Check that
   delivered increases, a recent write appears and the chart advances.
   Old points and a healthy broker alone cannot confirm fresh telemetry.
4. Present the comparison below from retained results. No experiment,
   firmware upload or service replacement is needed for this demo.

## Fresh installation

Clone with `git clone https://github.com/ng-gbao/DATN.git` and enter `DATN`.
Choose the physical Pi profile in [deployment modes](docs/DEPLOYMENT_MODES.md).
The co-hosted VM profile is available for simulation.

- [Server](Server/README.md) requires Ubuntu, Docker Engine with Compose v2,
  Python 3.13 and OpenSSL. In a fresh Server directory run
  `python3.13 scripts/provision.py`. Configure the reachable MQTT binding,
  certificate SAN and matching gateway credentials per the profile before
  running `docker compose up -d --build --wait`. The default loopback
  binding only serves local clients.
- [Gateway](Gateway/docs/DEPLOY_PI.md) uses Debian 13, Python 3.13,
  Mosquitto, OpenSSL and systemd. Follow the Pi guide for runtime installation,
  configure the local broker, Wi-Fi and clock services, and install the
  matching CA and account privately. Use [Gateway setup](Gateway/README.md)
  for VM bootstrap and isolated tests.
- [Node](Node/README.md) uses an ESP32-C3, BME280, AHT2x, ENS160, INA219 and the display
  and LED hardware described in the firmware guide. In Node use a Python
  virtual environment and run `python -m pip install -r requirements-build.txt`.
  Copy `include/secrets.example.h` to `include/secrets.h` on a fresh checkout,
  set local Wi-Fi, time and MQTT settings, then build with `pio run -e usb`.
  Use the board's actual port for `pio run -e usb -t upload`.
  PlatformIO installs the pinned Arduino platform and libraries.

## Repository and verification

The three component directories above contain their own manifests and tests.
[docs](docs/HISTORY.md) preserves historical reports and contracts.
`deploy/m04` supplies release templates, `tools` contains generators and
checks, and [experiments/m10](experiments/m10/README.md) contains the
isolated research harness. See [repository checks](docs/REPOSITORY_CHECKS.md)
for test dependencies and [hardware report](DATN_DEPLOYMENT_REPORT.md)
for the earlier deployment snapshot at `3689787`.

Consolidation kept all component and evidence paths. The root guide replaces
the older branch-specific walkthrough. Independent deployments require their
own generated telemetry modules and ACL files. Private reports, databases,
captures, backups and secrets stay outside Git.

## Research comparison

[M0 and M1](https://github.com/ng-gbao/DATN/tree/m10-baseline) share the
`m10-baseline` snapshot. M0 forwards raw occurrences for centralized decisions.
M1 decides at the edge using static forwarding policy.

[M2](https://github.com/ng-gbao/DATN/tree/m12-m2) paces forwarding from
the start of each attempt. PR #16 integrated this optional experiment into
`main`. It is **disabled by default**. The Gateway reads `attempt_start_pacing`
under `[outbox]` as false when omitted. Only an explicit `true` opts in.
The merge did not deploy M2 or change production settings.

Earlier tags preserve the hardware deployment (`hardware-verified`, formerly
`gateway-qualified-20261207`), integration (`m06-integration`) and adaptive
research (`m07-adaptive`). Historical reports retain their original names.

M13 two-device target at 10 offers/s, rounded from
`M13_target_comparison.csv` in the private archive.

| Metric | M0, one run | M1, two-run mean | M2, two-run mean |
|---|---:|---:|---:|
| Forward confirmations/s | 8.83 | 8.58 | 9.23 |
| All-window Influx writes/s | 8.82 | 8.58 | 9.23 |
| Offer-cohort Influx writes/s | 8.55 | 8.18 | 9.02 |
| Drain time (s) | 11.80 | 16.15 | 11.61 |

M13 reused the M12 pairs. Short windows, unequal replication, one Pi,
WLAN timing and policy limits preclude a hardware saturation claim.
M0 pending counts occurrences, M1/M2 count application records.
Physical publish timing is unbounded, so exact end-to-end latency is unknown.
Original roadmap acceptance remains unverified because the roadmap was unavailable.

M11 retains 102 unresolved G10 UUIDs despite a separate replay. Cohorts
differed and the third Noisy pair was excluded from the paired aggregate.
M12 original acceptance remains **PARTIAL** after a production health failure,
closed with documented exception. The first failed B attempt had 31 quota rejects.

For authorized verification use the original private
`m13-finalization-20261221.zip` with SHA-256
`b85bb1864b851977d7902dc22e8af2a17fef12685fc38ec9303e732f90782612`.
Consult `M13_REPORT.md`, `THESIS_TECHNICAL_HANDOVER.md`, the original
M11/M12 reports and retained measurement definitions before interpreting
the data. The public harness alone cannot reconstruct the private campaigns.

Optional offline checks from the root after Gateway bootstrap with pytest
and Mosquitto tools available on PATH.

```sh
python3 tools/check_links.py
PYTHONPATH=Gateway/src:Server Gateway/.venv/bin/python -m pytest -q experiments/m10
(cd Gateway && .venv/bin/python scripts/ci-test.py --unit-only)
```
