#pragma once

// Copy to secrets.h only if it is absent; keep all string macros defined.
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

// The Gateway AP supplies MQTT and synchronized UTC at 192.168.50.1.
// MQTT username must equal device ID. Use the existing Local Mosquitto password.
// Empty password disables telemetry; Wi-Fi, sensors, HTTP and OTA still work.
#define MQTT_DEVICE_ID "node_01"
#define MQTT_USERNAME "node_01"
#define MQTT_PASSWORD ""
