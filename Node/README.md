# Node firmware

Placeholder for future ESP32 firmware. No firmware is implemented here yet.

Nodes publish MQTT 3.1.1 telemetry at QoS 1 without retain to
`node/<device_id>/data`. Each device uses its own broker credentials and ACL.
The current contract is [the Gateway schema](../Gateway/config/node_data.schema.json)
and [the Server interface](../Server/SERVER_INTERFACE.md).
Use the Python mock nodes under `Gateway/scripts/node.py` for current tests.
Never commit device credentials or private keys.
