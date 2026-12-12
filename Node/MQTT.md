# ESP32-C3 MQTT publishers

The integration candidate builds the verified firmware 1.3.0 publisher from
[src/telemetry.cpp](src/telemetry.cpp). It uses the private `MQTT_DEVICE_ID`,
`MQTT_USERNAME`, and `MQTT_PASSWORD` settings documented in the
[firmware guide](C3_firmware.md#mqtt-telemetry-and-isolated-network-time).
PlatformIO builds the same publisher for USB and OTA. The SDK's bounded
outbox retains an immutable QoS 1 payload during retransmission.

## Historical M04.3 reference

The earlier publisher described below is preserved in main's history. Its
portable registry, serialization and queue tests remain as host-side reference
coverage. The test runner also exercises the firmware's shared INA219
implementation. The reference queue cases do not exercise the active ESP-IDF
outbox used by 1.3.0.

The pinned espressif32 8.0.0 Arduino toolchain supplies ESP-IDF esp-mqtt.
`esp_mqtt_client_enqueue(..., qos=1, retain=0, store=true)` is non-network-blocking;
`MQTT_EVENT_PUBLISHED` is the local broker PUBACK. PubSubClient is not used.
All client operations execute on a dedicated bounded FreeRTOS worker, so network
connection/stop waits do not run in the acquisition/HTTP/OTA loop.

Extend the existing ignored `include/secrets.h` using the public example. Never
replace an existing private file. Missing MQTT host/password disables publishing;
old private files without MQTT macros still compile. Username equals the logical
registered ID; node_01 emits combined Core, node_02 only its authorized gas subset.
The MQTT client ID combines identity, chip identifier and random boot suffix.
The source topic remains node/<device_id>/data, MQTT3.1.1, QoS1, retain false.

The default NTP source is the Pi's 192.168.50.1, not public Internet NTP. No packet
is created before SNTP synchronization. Clock trust expires after the configured
one-hour synchronization age. Physical sensor values require present/available,
valid status, finite registry bounds and 6000 ms environmental / 2000 ms power
age; stale or missing values are omitted, never clamped/zero/null. Empty packets
are skipped. Temperature fields are raw BME280/AHT2x; INA219 is the downstream
peripheral rail, not whole-board power.

Every five seconds a new snapshot receives one UUIDv4 and one millisecond UTC
timestamp. A two-entry fixed-size queue rejects new snapshots when full. One
native MQTT message is in flight. Reconnection uses 1–16 second backoff; ambiguous
10-second PUBACK waits reset the native client and retry the identical payload.
Queued/in-flight snapshots expire after 90 seconds with their original identity;
expired native outbox entries are destroyed before reconnecting. No timestamp is
refreshed, and Gateway's independent 120-second admission window remains.

Local broker PUBACK is not Gateway acceptance or Server storage. RAM queues do
not survive reboot; a subscriber gap can lose data after broker acknowledgment.
There is no end-to-end exactly-once or application receipt claim.

Verification: `python3 test/run_host.py` from Node or
`python3 Node/test/run_host.py` from the repository root. It runs 12 portable
telemetry scenarios plus all 30 existing INA219 cases. Firmware release gates:
`pio run -e usb`, `pio run -e ota`; PlatformIO verifies the 1966080-byte application
partition. OTA upload is a separate authorized hardware action, not a build step.
Physical MQTT/SNTP connectivity and scheduling remain deployment acceptance work.
