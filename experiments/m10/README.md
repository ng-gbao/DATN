# DATN M10 isolated processing testbed

M0 forwards source bytes under a durable transport occurrence ID and makes the source decision on Ubuntu. M1 uses the existing static decision and replay+Outbox transaction on the Pi. Both deliver through the same Consumer writer and actual isolated InfluxDB. Firmware and production services are outside the experiment.

## Run

Run from the branch root. Rediscover Pi and Ubuntu addresses and check production readiness, clock discipline, free disk and memory. The qualification capture filter pins both lab hosts and uplink 18887. Set M10_SERVER_IP to the isolated server address. If addresses change, update the explicitly checked endpoints and regenerate the test certificate before starting. Use the verified SSH key and pinned host alias. Ensure the isolated listener is permitted under the site's policy. Do not open production or experimental firewall ports automatically.

Build the experimental image with the Compose recipe. Provision a new run in a private directory. Example with the installed Mosquitto tools on PATH.

```sh
python3 experiments/m10/provision.py /tmp/datn-m10-build-vm m10-build m0 "${M10_SERVER_IP:?}"
docker compose --env-file /tmp/datn-m10-build-vm/compose.env -p datn-m10-build -f experiments/m10/compose.yaml build consumer
experiments/m10/run-physical.sh m0 m10-example0 /private/evidence/m0 500 on outage
experiments/m10/run-physical.sh m1 m10-example1 /private/evidence/m1 500 on outage
python3 experiments/m10/analyze.py /private/evidence/m0
python3 experiments/m10/analyze.py /private/evidence/m1
```

Only one experiment at a time uses the dedicated listeners. The wrapper provisions separate credentials and a TLS CA, brings up Server services, checks broker and Influx readiness, copies the isolated code and state profile to the Pi, starts a named transient unit with an 80 MiB limit, executes the exact-topic ACL probe and bounded cohort, writes evidence and stops the experimental stack. Set `M10_RESTART=1` for the Pi restart during the broker outage. Select `normal` instead of `outage` for one seven-input cohort, and choose `on` or `off` for tracing. These are qualification cohorts. M11 requires its separate workload scheduling and acceptance plan.

To start or stop Server services independently, use `experiments/m10/stack.sh start /tmp/datn-m10-example0-vm` or `stack.sh stop` with the same directory. A Pi unit only exists during a run. To stop it, use the pinned SSH connection and `sudo systemctl stop datn-m10-example0`. Keep the run state and logs after any refusal, stop or abort. A fresh run ID resets both hosts to new databases, a new broker session and new Influx volumes. The stack script rejects directories without the isolated marker. Its explicit reset command removes the run's named Server volumes and archives its experimental broker state. Use a new run ID after reset to avoid reusing Pi state and outstanding obligations.

## Checks

```sh
PYTHONPATH=Gateway/src:Server python -m pytest -q experiments/m10/test_equivalence.py
python tools/generate_m04_runtime.py --check
python Gateway/scripts/ci-test.py
python Server/scripts/verify.py
```

The Gateway test runner requires isolated Mosquitto and password tooling. The Server suite creates a disposable project. When Compose concurrently exports the same tag for both Consumer and setup services, build only the Consumer service first and start the disposable stack without rebuilding. Runtime secrets must remain in the private generated directories. Do not add archives, credentials, certificates with private keys, databases or PCAP files to Git.

At the Pi observation point the filtered capture yields directional IPv4 lengths, TCP/IP headers and detectable within-window duplicate sequence ranges. TLS payload decomposition remains unverified. The physical Node timestamp describes the source reading and is not a publish timestamp. Use separate source observations, monotonic durations and measured clock uncertainty for any cross-host latency. Consult the M10 report and approved M09 protocol for recorded metric denominators and M11 schedules.
