# M06.3 Repository Integration

M06.3 combines the physically qualified deployment baseline with the compatible development changes on main. The result is a local software candidate for M06.4. The physical qualification belongs to the baseline, and the candidate has not been deployed.

| Source | Commit |
|---|---|
| main | `00287a7fb121f58022a5870e1d9fc3651d00c298` |
| Verified hardware deployment | `3689787605ae737ee282fc68fdcb3d3a813f3b19` |
| Common ancestor | `ad8ef660c4dafd5c3bca5ffcf06c4958aba85aad` |

The three-way audit found 16 main-only commits and one deployment-only commit. The two conflicts were in `Node/src/main.cpp` and `Node/include/secrets.example.h`.

- **Gateway.** Kept the verified Pi unit dependency, hardening and resource limits. Main adds source QoS/retained admission, test broker limits and coverage. Topic identity, registry validation, per-device rate limiting, timestamp checks, the bounded ingress queue, atomic SQLite replay/Outbox commit, paced retry and TLS forwarding are preserved.
- **Node.** The firmware entrypoint, authenticated QoS 1 publisher, immutable SDK retransmissions, sensor freshness checks, and USB/OTA build targets match the verified 1.3.0 implementation. The older NodeMqtt adapter and its private configuration interface were superseded. The main branch's optional worker, two-entry reference queue and one-hour NTP policy are outside the active 1.3.0 path. Its portable contract tests and the firmware's shared INA219 tests remain useful and were retained.
- **Server.** Retained the verified 8884 port override and main's test tooling. The Consumer, TLS configuration, InfluxDB storage and Inbox were unchanged. The M04 dashboard was identical on both tips, and its generator and tests were retained.
- **Native deployment source.** Recovered the Wi-Fi Manager, native AP bootstrap and channel helper, units, service ordering, Chrony AP supplement and the VMware boot-order drop-in. The [Pi guide](../Gateway/docs/DEPLOY_PI.md#verified-native-wi-fi-and-ap-files) and [Server guide](../Server/docs/DEPLOYMENT.md#verified-vmware-startup-ordering) list destinations and manual prerequisites. Private Wi-Fi profiles, AP credentials, TLS material, environment, firewall rules, host addresses, and persistent state must come from the authorized installation.
- **Successful-switch cooldown.** The [tracked manager](../Gateway/scripts/datn-wifi-manager.py) matches the M06.2.1 patched SHA-256 `7847a99a9fe21798e1f730f88942f1ab3c0d5395041c06a6f2a5e243a4864aaf`. The original SHA-256 and byte-identical patch reversal were verified. The [12-case regression harness](../Gateway/tests/wifi_manager_regression.py) exercises the tracked implementation in isolation and runs in Gateway CI.

## Targeted verification

| Check | Result |
|---|---|
| Gateway unit runner | 185 passed |
| Gateway targeted transport and Outbox | 31 passed |
| Wi-Fi Manager | 12 passed; unpatched source reproduced 3 expected failures |
| Server unit and lint | 131 passed; lint passed |
| Isolated Server M04 pipeline | 15 passed |
| ESP32-C3 | 12 portable reference scenarios, 30 INA219 host cases, and both USB and OTA builds passed |
| Repository and public configuration | 39 tools tests; contract, generators, link, Compose, workflow path and secret checks passed |

The protected tag `gateway-qualified-20261207` still points to the deployment baseline. Device Identity, Data Validation & Processing, Rate Limiting, Anti-Replay and Logging & Monitoring remain PASS for that baseline. M06.1 moved Persistent Store-and-Forward to PASS. Automatic Wi-Fi Management remains PARTIAL pending an independent Pi recovery path and two available upstream networks. Adaptive Resource Management is NOT IMPLEMENTED. Qualification evidence remains under the original checkout's ignored reports.
