#include "telemetry.h"
#include "sensors.h"
#include "power_monitor.h"
#include "secrets.h"

#include <WiFi.h>
#include <atomic>
#include <esp_random.h>
#include <esp_sntp.h>
#include <mqtt_client.h>
#include <sys/time.h>
#include <time.h>

namespace {
constexpr char kBroker[] = "192.168.50.1";
constexpr uint32_t kPublishIntervalMs = 10000;
esp_mqtt_client_handle_t client = nullptr;
std::atomic<bool> connected{false};
std::atomic<bool> synchronized{false};
bool configured = false;
uint32_t lastPublishMs = 0;
uint32_t lastWaitLogMs = 0;
char topic[40];
char clientId[64];

void timeSynchronized(timeval *) {
    synchronized.store(true);
    Serial.println("[time] UTC synchronized with Gateway NTP");
}

void mqttEvent(void *, esp_event_base_t, int32_t eventId, void *data) {
    const auto event = static_cast<esp_mqtt_event_handle_t>(data);
    switch (eventId) {
        case MQTT_EVENT_CONNECTED:
            connected.store(true);
            Serial.println("[mqtt] Authenticated; MQTT 3.1.1, QoS 1, retain=false");
            break;
        case MQTT_EVENT_DISCONNECTED:
            connected.store(false);
            Serial.println("[mqtt] Disconnected; automatic retry enabled");
            break;
        case MQTT_EVENT_PUBLISHED:
            Serial.printf("[mqtt] Broker PUBACK packet_id=%d\n", event->msg_id);
            break;
        case MQTT_EVENT_ERROR:
            Serial.println("[mqtt] Connection error; check broker authentication and network");
            break;
        default: break;
    }
}

// Core profile: omit each unavailable, stale, nonfinite or out-of-contract value.
void appendNumber(String &fields, const char *name, double value, double low,
                  double high, unsigned &omitted, bool exclusive = false) {
    if (!isfinite(value) || (exclusive ? value <= low || value >= high
                                     : value < low || value > high)) {
        ++omitted;
        return;
    }
    // Nine significant digits preserve the sensor's float precision and bounds.
    char number[32];
    snprintf(number, sizeof(number), "%.9g", value);
    if (fields.length()) fields += ',';
    fields += '"'; fields += name; fields += "\":"; fields += number;
}

String measurements(uint32_t now, unsigned &omitted) {
    String fields;
    fields.reserve(512);
    const auto &s = Sensors::get();
    const auto &p = PowerMonitor::get();
    const bool environmentFresh = s.updatedAt != 0 && uint32_t(now - s.updatedAt) <= 6000;
    if (environmentFresh && s.bmeOK) {
        appendNumber(fields, "temperature_c", s.temperature, -40, 85, omitted);
        appendNumber(fields, "humidity_pct", s.humidity, 0, 100, omitted);
        appendNumber(fields, "pressure_hpa", s.pressure, 300, 1100, omitted);
    }
    if (environmentFresh && s.ahtOK) {
        appendNumber(fields, "aht2x_temperature_c", s.ahtTemperature, -40, 85, omitted);
        appendNumber(fields, "aht2x_humidity_pct", s.ahtHumidity, 0, 100, omitted);
    }
    if (environmentFresh && s.ensOK && s.ensStatus == 0 && s.aqi >= 1 && s.aqi <= 5) {
        appendNumber(fields, "aqi", s.aqi, 1, 5, omitted);
        appendNumber(fields, "tvoc_ppb", s.tvoc, 0, 65000, omitted);
        appendNumber(fields, "eco2_ppm", s.eco2, 400, 65000, omitted);
    }
    if (p.updatedAt != 0 && uint32_t(now - p.updatedAt) <= 2000 &&
        p.available && !p.outOfRange) {
        // Load voltage includes zero but excludes 16 V.
        if (p.loadVoltageV < 16)
            appendNumber(fields, "ina219_load_voltage_v", p.loadVoltageV, 0, 16, omitted);
        else ++omitted;
        appendNumber(fields, "ina219_current_ma", p.currentMa, -400, 400, omitted, true);
        appendNumber(fields, "ina219_power_mw", p.powerMw, -6400, 6400, omitted, true);
    }
    return fields;
}

bool startClient() {
    esp_sntp_set_time_sync_notification_cb(timeSynchronized);
    // The AP has no Internet route or DNS. Use the Pi's AP-only NTP listener.
    configTime(0, 0, kBroker);
    esp_mqtt_client_config_t config = {};
    config.broker.address.hostname = kBroker;
    config.broker.address.port = 1883;
    config.broker.address.transport = MQTT_TRANSPORT_OVER_TCP;
    config.credentials.username = MQTT_USERNAME;
    config.credentials.authentication.password = MQTT_PASSWORD;
    config.credentials.client_id = clientId;
    config.session.protocol_ver = MQTT_PROTOCOL_V_3_1_1;
    config.session.keepalive = 30;
    config.network.reconnect_timeout_ms = 5000;
    config.network.timeout_ms = 3000;
    config.buffer.size = 2304;
    config.outbox.limit = 4096;
    client = esp_mqtt_client_init(&config);
    if (!client) return false;
    if (esp_mqtt_client_register_event(client, MQTT_EVENT_ANY, mqttEvent, nullptr) != ESP_OK ||
        esp_mqtt_client_start(client) != ESP_OK) {
        esp_mqtt_client_destroy(client);
        client = nullptr;
        return false;
    }
    return true;
}
}  // namespace

void telemetryBegin() {
    // This physical assembly uses node_01's mixed-sensor Core profile.
    configured = strcmp(MQTT_DEVICE_ID, "node_01") == 0 &&
                 strcmp(MQTT_USERNAME, MQTT_DEVICE_ID) == 0 && MQTT_PASSWORD[0];
    snprintf(topic, sizeof(topic), "node/%s/data", MQTT_DEVICE_ID);
    snprintf(clientId, sizeof(clientId), "c3-%s-%012llx", MQTT_DEVICE_ID,
             static_cast<unsigned long long>(ESP.getEfuseMac()));
    Serial.println(configured ? "[mqtt] Core telemetry configured; waiting for Wi-Fi and UTC"
                              : "[mqtt] Disabled: configure node_01 credentials in secrets.h");
}

void telemetryUpdate() {
    if (!configured || WiFi.status() != WL_CONNECTED) return;
    if (!client && !startClient()) {
        configured = false;
        Serial.println("[mqtt] Client initialization failed");
        return;
    }
    const uint32_t now = millis();
    if (!synchronized.load()) {
        if (uint32_t(now - lastWaitLogMs) >= 30000) {
            lastWaitLogMs = now;
            Serial.println("[time] Waiting for Gateway NTP; telemetry suppressed");
        }
        return;
    }
    if (!connected.load() || uint32_t(now - lastPublishMs) < kPublishIntervalMs ||
        esp_mqtt_client_get_outbox_size(client) != 0) return;
    lastPublishMs = now;
    timeval tv;
    gettimeofday(&tv, nullptr);
    if (tv.tv_sec < 1704067200) return;
    tm utc;
    gmtime_r(&tv.tv_sec, &utc);
    char seconds[20], timestamp[25], uuid[37];
    if (strftime(seconds, sizeof(seconds), "%Y-%m-%dT%H:%M:%S", &utc) != 19) return;
    const unsigned utcMilliseconds = static_cast<unsigned>(tv.tv_usec / 1000) % 1000;
    snprintf(timestamp, sizeof(timestamp), "%s.%03uZ", seconds, utcMilliseconds);
    unsigned omitted = 0;
    const String fields = measurements(now, omitted);
    if (!fields.length()) {
        Serial.println("[mqtt] No fresh valid physical readings; snapshot skipped");
        return;
    }
    uint8_t bytes[16];
    esp_fill_random(bytes, sizeof(bytes));
    bytes[6] = (bytes[6] & 0x0F) | 0x40;
    bytes[8] = (bytes[8] & 0x3F) | 0x80;
    snprintf(uuid, sizeof(uuid),
             "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x",
             bytes[0], bytes[1], bytes[2], bytes[3], bytes[4], bytes[5], bytes[6], bytes[7],
             bytes[8], bytes[9], bytes[10], bytes[11], bytes[12], bytes[13], bytes[14], bytes[15]);
    String payload;
    payload.reserve(1024);
    payload = "{\"device_id\":\""; payload += MQTT_DEVICE_ID;
    payload += "\",\"message_id\":\""; payload += uuid;
    payload += "\",\"timestamp\":\""; payload += timestamp;
    payload += "\",\"measurements\":{"; payload += fields; payload += "}}";
    if (payload.length() > 2048) return;
    // At most one immutable QoS1 snapshot in RAM; SDK retries the original bytes.
    const int id = esp_mqtt_client_enqueue(client, topic, payload.c_str(), payload.length(), 1, 0, true);
    Serial.printf("[mqtt] %s packet_id=%d omitted=%u %s\n",
                  id >= 0 ? "queued" : "queue_failed", id, omitted, payload.c_str());
}
