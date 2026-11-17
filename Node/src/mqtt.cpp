#include "mqtt.h"
#include "mqtt_config.h"
#include "telemetry_core.h"
#include "sensors.h"
#include "power_monitor.h"
#include <WiFi.h>
#include <atomic>
#include <esp_sntp.h>
#include <esp_system.h>
#include <mqtt_client.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>
#include <sys/time.h>

namespace NodeMqtt {
namespace {
Telemetry::Queue queue;
SemaphoreHandle_t mutex = nullptr;
esp_mqtt_client_handle_t client = nullptr;
std::atomic<bool> connected{false}, synchronized{false};
std::atomic<uint32_t> lastSync{0};
std::atomic<int> ack{-1};
bool enabled = false;
char clientId[80], topic[48];
void clockSynchronized(timeval*) { lastSync = millis(); synchronized = true; }
void event(void*, esp_event_base_t, int32_t kind, void* argument) {
    auto e = static_cast<esp_mqtt_event_handle_t>(argument);
    if (kind == MQTT_EVENT_CONNECTED) connected = true;
    if (kind == MQTT_EVENT_DISCONNECTED || kind == MQTT_EVENT_ERROR) connected = false;
    if (kind == MQTT_EVENT_PUBLISHED) ack = e->msg_id;
}
void resetClient() {
    if (client) { esp_mqtt_client_stop(client); esp_mqtt_client_destroy(client); client = nullptr; }
    connected = false; ack = -1;
}
void worker(void*) {
    Telemetry::Backoff retry;
    Telemetry::Packet current;
    bool have = false, wasConnected = false;
    int packetId = -1; uint32_t attempted = 0;
    for (;;) {
        uint32_t now = millis();
        if (have && packetId >= 0 && ack.load() == packetId) {
            xSemaphoreTake(mutex, portMAX_DELAY); queue.pop(); xSemaphoreGive(mutex);
            have = false; packetId = -1; ack = -1;
            // Broker receipt only: Gateway acceptance and Influx storage remain unconfirmed.
            Serial.println("[mqtt] LOCAL_BROKER_PUBACK");
        }
        if (!have) {
            xSemaphoreTake(mutex, portMAX_DELAY); have = queue.peek(current); xSemaphoreGive(mutex);
        }
        if (have && uint32_t(now - current.captured) >= Telemetry::expiryMs) {
            // Clear the native volatile outbox too; never resend an expired snapshot.
            resetClient(); packetId = -1; wasConnected = false;
            xSemaphoreTake(mutex, portMAX_DELAY); queue.pop(); xSemaphoreGive(mutex);
            have = false; Serial.println("[mqtt] EXPIRED_BEFORE_CONFIRMATION");
        }
        if (client && ((packetId >= 0 && uint32_t(now - attempted) >= 10000) ||
                       (!connected && uint32_t(now - attempted) >= 5000) || WiFi.status() != WL_CONNECTED)) {
            resetClient(); packetId = -1; wasConnected = false; retry.failed(now);
        }
        if (!client && WiFi.status() == WL_CONNECTED && retry.due(now)) {
            esp_mqtt_client_config_t config{};
            config.broker.address.hostname = NODE_MQTT_HOST; config.broker.address.port = NODE_MQTT_PORT;
            config.broker.address.transport = MQTT_TRANSPORT_OVER_TCP;
            config.credentials.username = NODE_MQTT_DEVICE_ID;
            config.credentials.authentication.password = NODE_MQTT_PASSWORD;
            config.credentials.client_id = clientId; config.session.protocol_ver = MQTT_PROTOCOL_V_3_1_1;
            config.network.disable_auto_reconnect = true; config.network.timeout_ms = 1000;
            config.session.keepalive = 30; config.buffer.size = 2304;
            config.outbox.limit = 4096;
            client = esp_mqtt_client_init(&config); attempted = now;
            if (!client) retry.failed(now);
            else if (esp_mqtt_client_register_event(client, MQTT_EVENT_ANY, event, nullptr) != ESP_OK ||
                     esp_mqtt_client_start(client) != ESP_OK) { resetClient(); retry.failed(now); }
        }
        if (connected && !wasConnected) { retry.success(); wasConnected = true; }
        if (connected && have && packetId < 0) {
            // Native esp-mqtt genuinely supports outgoing QoS1/PUBACK. At most
            // one native outbox entry, plus two fixed-size application packets.
            ack = -1;
            packetId = esp_mqtt_client_enqueue(client, topic, current.bytes, current.length, 1, 0, true);
            attempted = now;
            if (packetId < 0) { resetClient(); wasConnected = false; retry.failed(now); }
        }
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}
} // namespace
void begin() {
    if (!NODE_MQTT_HOST[0] || !NODE_MQTT_PASSWORD[0] || !Telemetry::deviceValid(NODE_MQTT_DEVICE_ID)) {
        Serial.println("[mqtt] Disabled: configure registered identity, host and private password"); return;
    }
    mutex = xSemaphoreCreateMutex();
    if (!mutex) return;
    std::snprintf(clientId, sizeof(clientId), "c3-%s-%012llx-%08lx", NODE_MQTT_DEVICE_ID,
        static_cast<unsigned long long>(ESP.getEfuseMac()), static_cast<unsigned long>(esp_random()));
    std::snprintf(topic, sizeof(topic), "node/%s/data", NODE_MQTT_DEVICE_ID);
    sntp_set_time_sync_notification_cb(clockSynchronized);
    configTime(0, 0, NODE_NTP_SERVER);
    if (xTaskCreate(worker, "mqtt-publisher", 6144, nullptr, 1, nullptr) != pdPASS) {
        vSemaphoreDelete(mutex); mutex = nullptr; return;
    }
    enabled = true;
}
void update() {
    static uint32_t last = 0;
    const uint32_t now = millis();
    if (!enabled || uint32_t(now - last) < 5000) return;
    last = now;
    const auto& e = Sensors::get(); const auto& p = PowerMonitor::get();
    Telemetry::Snapshot s;
    s.environmentAt = e.updatedAt; s.powerAt = p.updatedAt;
    s.present[0] = e.bmePresent; s.present[1] = e.ahtPresent;
    s.present[2] = e.ensPresent; s.present[3] = p.present;
    s.available[0] = e.bmeOK; s.available[1] = e.ahtOK;
    s.available[2] = e.ensOK; s.available[3] = p.available;
    s.ensStatus = e.ensStatus; s.powerOutOfRange = p.outOfRange;
    const double values[] = {e.temperature,e.humidity,e.pressure,e.ahtTemperature,e.ahtHumidity,
        double(e.aqi),double(e.tvoc),double(e.eco2),p.loadVoltageV,p.currentMa,p.powerMw};
    static_assert(sizeof(values) / sizeof(values[0]) == Telemetry::fieldCount, "Core adapter/registry mismatch");
    std::memcpy(s.values, values, sizeof(values));
    uint8_t random[16]; esp_fill_random(random, sizeof(random));
    char uuid[37]; Telemetry::uuid4(random, uuid);
    timeval time{}; gettimeofday(&time, nullptr);
    Telemetry::Packet packet;
    bool validTime = synchronized && uint32_t(now - lastSync.load()) <= NODE_UTC_MAX_SYNC_AGE_MS;
    if (!Telemetry::build(s, NODE_MQTT_DEVICE_ID, uuid, uint64_t(time.tv_sec) * 1000 + time.tv_usec / 1000,
                           validTime, now, packet)) return;
    xSemaphoreTake(mutex, portMAX_DELAY);
    const bool queued = queue.push(packet);
    xSemaphoreGive(mutex);
    if (!queued) Serial.println("[mqtt] QUEUE_FULL: new snapshot omitted");
}
} // namespace NodeMqtt
