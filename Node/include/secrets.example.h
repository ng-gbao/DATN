#pragma once

// Copy to secrets.h only if it is absent; keep all five string macros defined.
// secrets.h is Git-ignored. Never commit Wi-Fi passwords or OTA passwords/hashes.
// Empty credentials let the firmware compile with Wi-Fi and OTA disabled.
#define WIFI_SSID ""
#define WIFI_PASSWORD ""
// Use a hostname without .local; match the OTA upload host if this changes.
#define OTA_HOSTNAME "esp32-c3"

// The configured uploader requires a 64-character lowercase SHA-256 hex digest
// of the exact UTF-8 password (no newline). Keep OTA_PASSWORD empty with a hash.
// Supply the matching ESP32_OTA_PASSWORD privately at upload time, not in Git.
// OTA_PASSWORD is the firmware fallback when the hash is empty; it does not
// satisfy the configured uploader's hash check. See ../C3_firmware.md.
#define OTA_PASSWORD_HASH ""
#define OTA_PASSWORD ""

// Optional MQTT: same username as logical ID; missing credentials disable MQTT.
// Local broker is confined to the isolated Node WLAN. Upstream remains TLS.
#define NODE_MQTT_HOST ""
#define NODE_MQTT_PORT 1883
#define NODE_MQTT_DEVICE_ID "node_01"
#define NODE_MQTT_PASSWORD ""
// The Pi supplies synchronized UTC to isolated Nodes; public NTP is not required.
#define NODE_NTP_SERVER "192.168.50.1"
#define NODE_UTC_MAX_SYNC_AGE_MS 3600000UL
