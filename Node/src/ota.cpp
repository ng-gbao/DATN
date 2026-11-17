#include "ota.h"
#include "sensors.h"
#include "power_monitor.h"
#include "display.h"
#include "led.h"

#include <Arduino.h>
#include <ArduinoOTA.h>
#include <WebServer.h>
#include <WiFi.h>
#include <esp_ota_ops.h>
#include <esp_timer.h>

#include "secrets.h"

namespace {
constexpr uint16_t kOtaPort = 3232;
constexpr uint32_t kReconnectIntervalMs = 15000;
WebServer server(80);
const char *version = "unknown";
bool servicesStarted = false;
bool otaEnabled = false;
bool wifiConfigured = false;
int previousWifiStatus = -1;
int previousProgress = -1;
uint32_t lastConnectAttemptMs = 0;
uint32_t lastStatusLogMs = 0;
IPAddress serviceIp;

void appendFloat(String &json, const char *key, float value) {
    json += '"'; json += key; json += "\":";
    json += isfinite(value) ? String(value, 2) : String("null");
}

void appendSensorStats(String &json) {
    const Sensors::Reading &d = Sensors::get();
    json += ",\"total_psram\":"; json += ESP.getPsramSize();
    json += ",\"free_psram\":"; json += ESP.getFreePsram();
    json += ",\"sensors\":{\"bme280\":{\"available\":";
    json += d.bmeOK ? "true" : "false";
    json += ",\"present\":"; json += d.bmePresent ? "true" : "false";
    json += ','; appendFloat(json, "temperature_c", d.temperature);
    json += ','; appendFloat(json, "temperature_calibrated_c", d.temperatureCal);
    json += ','; appendFloat(json, "temperature_offset_c", Sensors::BME280_TEMP_OFFSET);
    json += ','; appendFloat(json, "humidity_percent", d.humidity);
    json += ','; appendFloat(json, "pressure_hpa", d.pressure);
    json += "},\"aht2x\":{\"available\":"; json += d.ahtOK ? "true" : "false";
    json += ",\"present\":"; json += d.ahtPresent ? "true" : "false";
    json += ','; appendFloat(json, "temperature_c", d.ahtTemperature);
    json += ','; appendFloat(json, "temperature_calibrated_c", d.ahtTemperatureCal);
    json += ','; appendFloat(json, "temperature_offset_c", Sensors::AHT2X_TEMP_OFFSET);
    json += ','; appendFloat(json, "humidity_percent", d.ahtHumidity);
    json += "},\"ens160\":{\"available\":"; json += d.ensOK ? "true" : "false";
    json += ",\"present\":"; json += d.ensPresent ? "true" : "false";
    json += ",\"status\":"; json += d.ensStatus == 0xFF ? String("null") : String(d.ensStatus);
    json += ",\"aqi\":"; json += d.ensOK ? String(d.aqi) : String("null");
    json += ",\"tvoc_ppb\":"; json += d.ensOK ? String(d.tvoc) : String("null");
    json += ",\"eco2_ppm\":"; json += d.ensOK ? String(d.eco2) : String("null");
    json += ",\"compensation_source\":\""; json += d.ensCompensationSource;
    json += "\"}},\"sensor_updated_ms\":"; json += d.updatedAt;
    json += ",\"display_available\":"; json += Display::isAvailable() ? "true" : "false";
}

void appendPowerStats(String &json) {
    const PowerMonitor::Reading &d = PowerMonitor::get();
    json += ",\"power\":{\"present\":"; json += d.present ? "true" : "false";
    json += ",\"available\":"; json += d.available ? "true" : "false";
    json += ",\"out_of_range\":"; json += d.outOfRange ? "true" : "false";
    json += ",\"shunt_ohms\":"; json += String(PowerMonitor::SHUNT_OHMS, 4);
    json += ','; appendFloat(json, "load_voltage_v", d.loadVoltageV);
    json += ','; appendFloat(json, "supply_voltage_v", d.supplyVoltageV);
    json += ','; appendFloat(json, "shunt_voltage_mv", d.shuntVoltageMv);
    json += ','; appendFloat(json, "current_ma", d.currentMa);
    json += ','; appendFloat(json, "power_mw", d.powerMw);
    json += ",\"updated_ms\":"; json += d.updatedAt;
    json += '}';
}

const char *wifiStatusName(int status) {
    switch (status) {
        case WL_IDLE_STATUS: return "idle";
        case WL_NO_SSID_AVAIL: return "network unavailable";
        case WL_SCAN_COMPLETED: return "scan completed";
        case WL_CONNECTED: return "connected";
        case WL_CONNECT_FAILED: return "connection failed";
        case WL_CONNECTION_LOST: return "connection lost";
        case WL_DISCONNECTED: return "disconnected";
        default: return "unknown";
    }
}

void sendStats() {
    const bool connected = WiFi.status() == WL_CONNECTED;
    const String ip = connected ? WiFi.localIP().toString() : String("0.0.0.0");
    const String mac = WiFi.macAddress();
    const esp_partition_t *running = esp_ota_get_running_partition();
    const esp_partition_t *next = esp_ota_get_next_update_partition(nullptr);
    char rssi[16] = "null";
    if (connected) snprintf(rssi, sizeof(rssi), "%ld", static_cast<long>(WiFi.RSSI()));
    char json[896];
    const int length = snprintf(
        json, sizeof(json),
        "{\"firmware\":\"%s\",\"chip_model\":\"%s\",\"chip_revision\":%u,"
        "\"cpu_mhz\":%lu,\"flash_size\":%lu,\"firmware_size\":%lu,"
        "\"free_heap\":%lu,\"min_free_heap\":%lu,\"uptime_seconds\":%llu,"
        "\"wifi_rssi\":%s,\"local_ip\":\"%s\",\"mac_address\":\"%s\","
        "\"ota_enabled\":%s,\"ota_port\":%u,\"running_partition\":\"%s\","
        "\"ota_slot_size\":%lu,\"next_ota_slot_size\":%lu}",
        version, ESP.getChipModel(), ESP.getChipRevision(),
        static_cast<unsigned long>(ESP.getCpuFreqMHz()),
        static_cast<unsigned long>(ESP.getFlashChipSize()),
        static_cast<unsigned long>(ESP.getSketchSize()),
        static_cast<unsigned long>(ESP.getFreeHeap()),
        static_cast<unsigned long>(ESP.getMinFreeHeap()),
        static_cast<unsigned long long>(esp_timer_get_time() / 1000000ULL),
        rssi, ip.c_str(), mac.c_str(), otaEnabled ? "true" : "false", kOtaPort,
        running ? running->label : "unknown",
        static_cast<unsigned long>(running ? running->size : 0),
        static_cast<unsigned long>(next ? next->size : 0));
    if (length < 0 || static_cast<size_t>(length) >= sizeof(json)) {
        server.send(500, "application/json", "{\"error\":\"stats overflow\"}");
        return;
    }
    String response;
    response.reserve(2048);
    response = json;
    response.remove(response.length() - 1);
    appendSensorStats(response);
    appendPowerStats(response);
    response += '}';
    server.sendHeader("Cache-Control", "no-store");
    server.send(200, "application/json", response);
}

void stopServices() {
    if (!servicesStarted) return;
    server.stop();
    if (otaEnabled) ArduinoOTA.end();
    servicesStarted = false;
    Serial.println("[network] Services paused until Wi-Fi reconnects");
}

void startServices() {
    serviceIp = WiFi.localIP();
    server.begin();
    if (otaEnabled) ArduinoOTA.begin();
    servicesStarted = true;
    Serial.printf("[wifi] IP: %s, RSSI: %ld dBm\n",
                  serviceIp.toString().c_str(), static_cast<long>(WiFi.RSSI()));
    Serial.printf("[http] http://%s/stats\n", serviceIp.toString().c_str());
    if (otaEnabled) {
        Serial.printf("[ota] Initialized: %s, port %u, password authentication enabled\n",
                      OTA_HOSTNAME, kOtaPort);
    }
}
}  // namespace

void otaBegin(const char *firmwareVersion) {
    version = firmwareVersion;
    server.on("/stats", HTTP_GET, sendStats);
    server.on("/", HTTP_GET, []() {
        server.send(200, "text/plain", "ESP32-C3 IoT Node\nGET /stats for system and sensor data.\n");
    });
    server.onNotFound([]() {
        server.send(404, "application/json", "{\"error\":\"not found\"}");
    });
    ArduinoOTA.setHostname(OTA_HOSTNAME);
    ArduinoOTA.setPort(kOtaPort);
    ArduinoOTA.setRebootOnSuccess(true);
    if (OTA_PASSWORD_HASH[0] != '\0') {
        ArduinoOTA.setPasswordHash(OTA_PASSWORD_HASH);
        otaEnabled = true;
    } else if (OTA_PASSWORD[0] != '\0') {
        ArduinoOTA.setPassword(OTA_PASSWORD);
        otaEnabled = true;
    } else {
        Serial.println("[ota] Disabled: set ESP32_OTA_PASSWORD before building");
    }
    ArduinoOTA.onStart([]() {
        previousProgress = -1;
        LED::setOTAActive();
        LED::update();
        Serial.printf("[ota] Starting %s update\n",
                      ArduinoOTA.getCommand() == U_FLASH ? "firmware" : "filesystem");
    });
    ArduinoOTA.onProgress([](unsigned int progress, unsigned int total) {
        LED::update();
        const int percent = total ? static_cast<int>(100ULL * progress / total) : 0;
        if (percent / 10 != previousProgress / 10 || previousProgress < 0) {
            Serial.printf("[ota] Progress: %d%%\n", percent);
            previousProgress = percent;
        }
    });
    ArduinoOTA.onEnd([]() {
        LED::setOTAResult(true);
        LED::update();
        Serial.println("\n[ota] Update complete; rebooting into new firmware");
        Serial.flush();
    });
    ArduinoOTA.onError([](ota_error_t error) {
        LED::setOTAResult(false);
        LED::update();
        const char *reason = "unknown";
        switch (error) {
            case OTA_AUTH_ERROR: reason = "authentication failed"; break;
            case OTA_BEGIN_ERROR: reason = "cannot begin update (check slot size)"; break;
            case OTA_CONNECT_ERROR: reason = "cannot connect to uploader"; break;
            case OTA_RECEIVE_ERROR: reason = "firmware receive failed"; break;
            case OTA_END_ERROR: reason = "firmware validation/finalization failed"; break;
        }
        Serial.printf("[ota] Error %u: %s\n", error, reason);
    });
    WiFi.persistent(false);
    WiFi.mode(WIFI_STA);
    WiFi.setHostname(OTA_HOSTNAME);
    WiFi.setAutoReconnect(true);
    WiFi.setSleep(false);
    wifiConfigured = WIFI_SSID[0] != '\0';
    if (wifiConfigured) {
        Serial.println("[wifi] Connecting asynchronously");
        WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
        lastConnectAttemptMs = millis();
    } else {
        Serial.println("[wifi] Not configured: edit include/secrets.h and rebuild");
    }
}

void otaHandle() {
    const int status = WiFi.status();
    if (status != previousWifiStatus) {
        Serial.printf("[wifi] State: %s (%d)\n", wifiStatusName(status), status);
        previousWifiStatus = status;
    }
    if (status == WL_CONNECTED) {
        const IPAddress currentIp = WiFi.localIP();
        if (currentIp == IPAddress(0, 0, 0, 0)) return;
        if (servicesStarted && currentIp != serviceIp) stopServices();
        if (!servicesStarted) startServices();
        if (otaEnabled) ArduinoOTA.handle();
        server.handleClient();
        const uint32_t now = millis();
        if (now - lastStatusLogMs >= 30000) {
            lastStatusLogMs = now;
            Serial.printf("[status] Firmware %s, IP %s, RSSI %ld dBm, free heap %lu\n",
                          version, serviceIp.toString().c_str(), static_cast<long>(WiFi.RSSI()),
                          static_cast<unsigned long>(ESP.getFreeHeap()));
        }
    } else {
        stopServices();
        const uint32_t now = millis();
        if (wifiConfigured && now - lastConnectAttemptMs >= kReconnectIntervalMs) {
            lastConnectAttemptMs = now;
            Serial.println("[wifi] Retrying connection");
            WiFi.reconnect();
        }
    }
}
