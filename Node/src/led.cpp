#include "led.h"
#include "i2c.h"

#include <Arduino.h>
#include <WiFi.h>
#if C3_LED_TYPE == 2
#include <Adafruit_NeoPixel.h>
#endif

namespace LED {
namespace {

constexpr int LED_PIN = C3_LED_PIN;
constexpr uint8_t BRIGHTNESS = 20;    // 0..255, keep the onboard LED comfortable.
constexpr uint32_t CONNECT_BLINK_MS = 500;
constexpr uint32_t DISCONNECT_BLINK_MS = 350;
constexpr uint32_t OTA_BLINK_MS = 250;
constexpr uint32_t RESULT_HOLD_MS = 2000;

enum class OTAMode : uint8_t { None, Uploading, Success, Failure };

#if C3_LED_TYPE == 2
Adafruit_NeoPixel pixel(1, LED_PIN, NEO_GRB + NEO_KHZ800);
#endif
bool initialized = false;
bool everConnected = false;
OTAMode otaMode = OTAMode::None;
uint32_t resultSince = 0;
uint32_t lastColor = UINT32_MAX;

uint32_t rgb(uint8_t r, uint8_t g, uint8_t b) {
    return (uint32_t(r) << 16) | (uint32_t(g) << 8) | b;
}

void showColor(uint32_t color) {
    if (color == lastColor) return;
#if C3_LED_TYPE == 2
    pixel.setPixelColor(0, color);
    pixel.show();
#elif C3_LED_TYPE == 1
    const bool on = color != 0;
    digitalWrite(LED_PIN, (on == bool(C3_LED_ACTIVE_HIGH)) ? HIGH : LOW);
#endif
    lastColor = color;
}

} // namespace

void begin() {
#if C3_LED_TYPE == 2
    pixel.begin();
    pixel.setBrightness(BRIGHTNESS);
    pixel.clear();
    pixel.show();
#elif C3_LED_TYPE == 1
    pinMode(LED_PIN, OUTPUT);
#else
    Serial.println("[LED] Disabled; no status LED hardware assumed");
    return;
#endif
    initialized = true;
    lastColor = UINT32_MAX;
    Serial.printf("[LED] Type %u initialized on GPIO%d\n", C3_LED_TYPE, LED_PIN);
    update();
}

void setOTAActive() {
    otaMode = OTAMode::Uploading;
}

void setOTAResult(bool success) {
    otaMode = success ? OTAMode::Success : OTAMode::Failure;
    resultSince = millis();
}

void update() {
    if (!initialized) return;

    const uint32_t now = millis();
    const bool connected = (WiFi.status() == WL_CONNECTED);
    if (connected) everConnected = true;

    if ((otaMode == OTAMode::Success || otaMode == OTAMode::Failure) &&
        now - resultSince >= RESULT_HOLD_MS) {
        otaMode = OTAMode::None;
    }

    uint32_t color = 0;
    switch (otaMode) {
        case OTAMode::Uploading:
            // Blue blink: firmware OTA in progress.
            color = (now / OTA_BLINK_MS) % 2 == 0 ? rgb(0, 0, 255) : 0;
            break;
        case OTAMode::Success:
            color = rgb(0, 255, 255); // Cyan briefly before OTA reboot.
            break;
        case OTAMode::Failure:
            color = rgb(255, 0, 255); // Magenta briefly on OTA failure.
            break;
        case OTAMode::None:
            if (connected) {
                color = rgb(0, 255, 0); // Green: online.
            } else if (everConnected) {
                // Red blink: previously online, now disconnected.
                color = (now / DISCONNECT_BLINK_MS) % 2 == 0
                    ? rgb(255, 0, 0) : 0;
            } else {
                // Yellow blink: startup / searching for Wi-Fi.
                color = (now / CONNECT_BLINK_MS) % 2 == 0
                    ? rgb(255, 160, 0) : 0;
            }
            break;
    }

    showColor(color);
}

} // namespace LED
