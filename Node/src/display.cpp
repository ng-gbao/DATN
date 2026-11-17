#include "display.h"
#include "sensors.h"
#include "power_monitor.h"
#include "i2c.h"

#include <Arduino.h>
#include <WiFi.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// ESP-IDF Wi-Fi driver information (PHY capability, not actual throughput).
#include <esp_wifi.h>
#include <esp_timer.h>
#include <driver/gpio.h>

namespace Display {
namespace {

constexpr int WIDTH = 128;
constexpr int HEIGHT = 64;
constexpr int RESET_PIN = -1;
constexpr uint8_t OLED_ADDR = 0x3C;

// Default tactile switch wiring: connect GPIO10 to 3.3 V when pressed (active HIGH).
// Configure module polarity and GPIO in i2c.h; -1 disables the button.
constexpr int BUTTON_PIN = C3_BUTTON_PIN;
constexpr uint8_t BUTTON_ACTIVE_LEVEL = C3_BUTTON_ACTIVE_HIGH ? HIGH : LOW;
constexpr uint8_t BUTTON_PIN_MODE = C3_BUTTON_ACTIVE_HIGH ? INPUT_PULLDOWN : INPUT_PULLUP;
constexpr uint32_t DEBOUNCE_MS = 40;
constexpr uint32_t DISPLAY_INTERVAL_MS = 1000;

Adafruit_SSD1306 oled(WIDTH, HEIGHT, &Wire, RESET_PIN);

enum class Page : uint8_t { Sensors = 0, Network = 1, Power = 2, Count };
Page currentPage = Page::Sensors;
constexpr uint8_t PAGE_COUNT = static_cast<uint8_t>(Page::Count);
const char *pageName(Page page) {
    switch (page) {
        case Page::Sensors: return "Sensors";
        case Page::Network: return "Network";
        case Page::Power: return "Power";
        default: return "Unknown";
    }
}
bool ready = false;
uint32_t lastUpdate = 0;
bool forceRedraw = true;

// Debounced level: a page switch occurs only on a new press.
bool lastRawPressed = false;
bool stablePressed = false;
uint32_t lastButtonChange = 0;
bool buttonDiagnostics = false;
uint32_t rawEdges = 0, validPresses = 0, buttonPageTransitions = 0;
uint32_t pressStartedMs = 0, lastHoldMs = 0;
uint32_t renderAttempts = 0, lastRenderMs = 0, lastRenderDurationMs = 0;
uint32_t maxRenderDurationMs = 0, lastPeriodicIntervalMs = 0;

// ESP32-C3 is single-stream 802.11b/g/n.
// PHY MAX is the highest standard PHY rate possible for the connected
// protocol and current channel width; it is NOT measured throughput,
// nor necessarily the rate being used for individual frames.
String wifiPhyMax() {
    wifi_ap_record_t ap = {};
    if (esp_wifi_sta_get_ap_info(&ap) != ESP_OK)
        return "--";

    if (ap.phy_11n) {
        wifi_bandwidth_t bandwidth = WIFI_BW_HT20;
        if (esp_wifi_get_bandwidth(WIFI_IF_STA, &bandwidth) != ESP_OK)
            return "--";
        return bandwidth == WIFI_BW_HT40 ? "150 Mbps" : "72 Mbps";
    }
    if (ap.phy_11g) return "54 Mbps";
    if (ap.phy_11b) return "11 Mbps";
    return "--";
}

uint8_t prefixLength(IPAddress mask) {
    // Count only valid consecutive 1-bits, i.e. proper CIDR netmasks.
    bool zeroSeen = false;
    uint8_t bits = 0;
    for (int octet = 0; octet < 4; ++octet) {
        uint8_t value = mask[octet];
        for (int bit = 7; bit >= 0; --bit) {
            const bool isOne = (value & (1U << bit)) != 0;
            if (!isOne) zeroSeen = true;
            else {
                if (zeroSeen) return 255; // Invalid non-contiguous mask.
                ++bits;
            }
        }
    }
    return bits;
}

void drawUptime(uint32_t now) {
    const uint32_t secs = static_cast<uint32_t>(esp_timer_get_time() / 1000000ULL);
    const uint32_t days = secs / 86400UL;
    const uint32_t hours = (secs / 3600UL) % 24UL;
    const uint32_t minutes = (secs / 60UL) % 60UL;
    const uint32_t seconds = secs % 60UL;
    oled.print("UP: ");
    if (days) {
        oled.printf("%lud %02luh %02lum", (unsigned long)days,
                    (unsigned long)hours, (unsigned long)minutes);
    } else {
        oled.printf("%02luh %02lum %02lus", (unsigned long)hours,
                    (unsigned long)minutes, (unsigned long)seconds);
    }
    oled.println();
}

void updateButton(uint32_t now) {
    if (BUTTON_PIN < 0) return;
    const bool rawPressed = (digitalRead(BUTTON_PIN) == BUTTON_ACTIVE_LEVEL);
    if (rawPressed != lastRawPressed) {
        ++rawEdges;
        lastRawPressed = rawPressed;
        lastButtonChange = now;
        if (buttonDiagnostics) Serial.printf("[button] ms=%lu raw=%u pressed=%s\n",
            static_cast<unsigned long>(now), rawPressed ? BUTTON_ACTIVE_LEVEL : !BUTTON_ACTIVE_LEVEL,
            rawPressed ? "true" : "false");
    }
    if ((uint32_t)(now - lastButtonChange) >= DEBOUNCE_MS &&
        rawPressed != stablePressed) {
        stablePressed = rawPressed;
        if (stablePressed) {
            ++validPresses;
            ++buttonPageTransitions;
            pressStartedMs = now;
            currentPage = static_cast<Page>((static_cast<uint8_t>(currentPage) + 1) % PAGE_COUNT);
            forceRedraw = true;
            Serial.printf("[OLED] Page: %s\n",
                          pageName(currentPage));
        } else {
            lastHoldMs = now - pressStartedMs;
        }
        if (buttonDiagnostics) Serial.printf("[button] ms=%lu stable_pressed=%s presses=%lu transitions=%lu last_hold_ms=%lu\n",
            static_cast<unsigned long>(now), stablePressed ? "true" : "false",
            static_cast<unsigned long>(validPresses), static_cast<unsigned long>(buttonPageTransitions),
            static_cast<unsigned long>(lastHoldMs));
    }
}

void drawHeader(const char* title, const char* number, int contentY = 15) {
    oled.setCursor(0, 0);
    oled.print(title);
    oled.setCursor(110, 0);
    oled.print(number);
    oled.drawFastHLine(0, 10, WIDTH, SSD1306_WHITE);
    oled.setCursor(0, contentY);
}

void drawSensors() {
    drawHeader("C3-NODE-SENSORS", "1/3", 18);
    const Sensors::Reading& d = Sensors::get();

    if (d.bmeOK) {
        oled.print("T: ");
        oled.print(d.temperatureCal, 1);
        oled.print(" C H: ");
        oled.print(d.humidity, 0);
        oled.println("%");
        oled.print("P: ");
        oled.print(d.pressure, 1);
        oled.println(" hPa");
    } else if (d.ahtOK) {
        oled.print("T: ");
        oled.print(d.ahtTemperatureCal, 1);
        oled.print(" C H: ");
        oled.print(d.ahtHumidity, 0);
        oled.println("%");
        oled.println("BME280 unavailable");
    } else {
        oled.println("Sensors unavailable");
        oled.println();
    }

    if (d.ensOK) {
        oled.print("AQI: ");
        oled.println(d.aqi);
        oled.print("TVOC: ");
        oled.print(d.tvoc);
        oled.println(" ppb");
        oled.print("eCO2: ");
        oled.print(d.eco2);
        oled.println(" ppm");
    } else {
        oled.println("ENS160 not ready");
    }
}

void drawNetwork(uint32_t now) {
    const bool connected = (WiFi.status() == WL_CONNECTED);
    // Connected is part of the header; no extra Wi-Fi status row.
    drawHeader(connected ? "NETWORK CONNECTED" : "NETWORK OFFLINE", "2/3", 17);

    if (connected) {
        // Five compact lines below the header: y = 17,25,33,41,49.
        String ssid = WiFi.SSID();
        if (ssid.length() > 15) ssid = ssid.substring(0, 15);
        oled.print("SSID: ");
        oled.println(ssid);

        const uint8_t cidr = prefixLength(WiFi.subnetMask());
        oled.print("IP: ");
        oled.print(WiFi.localIP());
        if (cidr <= 32) {
            oled.print('/');
            oled.println(cidr);
        } else {
            oled.println("/?");
        }

        oled.print("RSSI: ");
        oled.print(WiFi.RSSI());
        oled.println(" dBm");
    } else {
        oled.println("SSID: --");
        oled.println("IP: --");
        oled.println("RSSI: --");
    }

    oled.print("PHY MAX: ");
    oled.println(connected ? wifiPhyMax() : "--");
    drawUptime(now);
}

void drawPower() {
    drawHeader("SENSORS + OLED", "3/3", 17);
    const PowerMonitor::Reading &d = PowerMonitor::get();
    if (!d.available) {
        oled.println(d.outOfRange ? "INA219 out of range" : "INA219 unavailable");
        oled.println("Check load wiring");
        return;
    }
    oled.printf("Load:   %.3f V\n", d.loadVoltageV);
    oled.printf("Total:  %.2f mA\n", d.currentMa);
    oled.printf("Power:  %.2f mW\n", d.powerMw);
    oled.printf("Supply: %.3f V\n", d.supplyVoltageV);
    oled.printf("Shunt:  %.2f mV\n", d.shuntVoltageMv);
}

}  // namespace

void begin() {
    Serial.println("[OLED] Initializing...");
    if (BUTTON_PIN >= 0) pinMode(BUTTON_PIN, BUTTON_PIN_MODE);
    lastRawPressed = BUTTON_PIN >= 0 && (digitalRead(BUTTON_PIN) == BUTTON_ACTIVE_LEVEL);
    stablePressed = lastRawPressed; // Do not switch pages during boot.
    lastButtonChange = millis();

    // I2C bus already initialized elsewhere.
    if (!I2C::present(OLED_ADDR)) {
        ready = false;
        Serial.println("[OLED] Not detected at 0x3C; continuing without display");
        return;
    }
    ready = oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR, true, false);
    if (!ready) {
        Serial.println("[OLED] Initialization failed");
        return;
    }
    oled.clearDisplay();
    oled.setTextColor(SSD1306_WHITE);
    oled.setTextSize(1);
    oled.setCursor(0, 0);
    oled.println("ESP32-C3 IoT Node");
    oled.println();
    oled.println("Initializing...");
    oled.display();
    Serial.printf("[OLED] Ready; button GPIO%d, active %s\n", BUTTON_PIN,
                  C3_BUTTON_ACTIVE_HIGH ? "HIGH" : "LOW");
}

void update() {
    const uint32_t now = millis();
    updateButton(now); // Called every loop, not only once per second.
    if (!ready) return;
    if (!forceRedraw && (uint32_t)(now - lastUpdate) < DISPLAY_INTERVAL_MS)
        return;

    if (!I2C::present(OLED_ADDR)) {
        ready = false;
        Serial.println("[OLED] Disconnected; continuing without display");
        return;
    }

    if (!forceRedraw) lastPeriodicIntervalMs = now - lastUpdate;
    forceRedraw = false;
    lastUpdate = now;
    oled.clearDisplay();
    oled.setTextSize(1);
    oled.setTextColor(SSD1306_WHITE);
    switch (currentPage) {
        case Page::Sensors: drawSensors(); break;
        case Page::Network: drawNetwork(now); break;
        case Page::Power: drawPower(); break;
        default: break;
    }
    const uint32_t renderStartedMs = millis();
    oled.display();
    lastRenderDurationMs = millis() - renderStartedMs;
    if (lastRenderDurationMs > maxRenderDurationMs) maxRenderDurationMs = lastRenderDurationMs;
    lastRenderMs = millis();
    ++renderAttempts;
}

bool isAvailable() { return ready; }

void setButtonDiagnostics(bool enabled) {
    buttonDiagnostics = enabled;
    Serial.printf("[button] Edge tracing %s\n", enabled ? "enabled" : "disabled");
}

void selectPage(unsigned int page) {
    if (page >= PAGE_COUNT) return;
    currentPage = static_cast<Page>(page);
    forceRedraw = true;
    Serial.printf("[OLED] Diagnostic page selection: %s\n", pageName(currentPage));
}

void printDiagnostics() {
    gpio_io_config_t config = {};
    const bool configRead = BUTTON_PIN >= 0 && gpio_get_io_config(static_cast<gpio_num_t>(BUTTON_PIN), &config) == ESP_OK;
    uint32_t checksum = 2166136261UL;
    uint16_t nonzero = 0;
    if (ready && oled.getBuffer()) {
        for (size_t i = 0; i < WIDTH * HEIGHT / 8; ++i) {
            const uint8_t value = oled.getBuffer()[i];
            checksum = (checksum ^ value) * 16777619UL;
            if (value) ++nonzero;
        }
    }
    Serial.printf("[diag] {\"kind\":\"display_button\",\"oled_initialized\":%s,\"page\":%u,"
                  "\"width\":%d,\"height\":%d,\"render_attempts\":%lu,\"last_render_ms\":%lu,"
                  "\"last_render_duration_ms\":%lu,\"max_render_duration_ms\":%lu,\"periodic_interval_ms\":%lu,"
                  "\"framebuffer_nonzero_bytes\":%u,\"framebuffer_checksum\":%lu,\"button_gpio\":%d,"
                  "\"button_active_level\":%u,\"debounce_ms\":%lu,\"raw_level\":%d,\"stable_pressed\":%s,"
                  "\"raw_edges\":%lu,\"valid_presses\":%lu,\"button_page_transitions\":%lu,\"last_hold_ms\":%lu,"
                  "\"gpio_config_read\":%s,\"input_enabled\":%s,\"pullup_enabled\":%s,\"pulldown_enabled\":%s}\n",
                  ready ? "true" : "false", static_cast<unsigned int>(currentPage), WIDTH, HEIGHT,
                  static_cast<unsigned long>(renderAttempts), static_cast<unsigned long>(lastRenderMs),
                  static_cast<unsigned long>(lastRenderDurationMs), static_cast<unsigned long>(maxRenderDurationMs),
                  static_cast<unsigned long>(lastPeriodicIntervalMs), nonzero, static_cast<unsigned long>(checksum),
                  BUTTON_PIN, BUTTON_ACTIVE_LEVEL, static_cast<unsigned long>(DEBOUNCE_MS),
                  BUTTON_PIN >= 0 ? digitalRead(BUTTON_PIN) : -1, stablePressed ? "true" : "false",
                  static_cast<unsigned long>(rawEdges), static_cast<unsigned long>(validPresses),
                  static_cast<unsigned long>(buttonPageTransitions), static_cast<unsigned long>(lastHoldMs),
                  configRead ? "true" : "false", config.ie ? "true" : "false",
                  config.pu ? "true" : "false", config.pd ? "true" : "false");
}

} // namespace Display
