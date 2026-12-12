#include <Arduino.h>

#include "ota.h"
#include "i2c.h"
#include "sensors.h"
#include "power_monitor.h"
#include "display.h"
#include "led.h"
#include "telemetry.h"

constexpr char FIRMWARE_VERSION[] = "1.3.0";

namespace {
bool buttonDiagnostics = false;
void handleDiagnostics() {
    // Local UART diagnostics only. No new network control endpoint.
    if (!Serial.available()) return;
    switch (Serial.read()) {
        case 'i': I2C::scanI2C(); break;
        case 'd':
            I2C::printDiagnostics();
            Sensors::printDiagnostics();
            PowerMonitor::printDiagnostics();
            Display::printDiagnostics();
            break;
        case 'b':
            buttonDiagnostics = !buttonDiagnostics;
            Display::setButtonDiagnostics(buttonDiagnostics);
            break;
        case '1': Display::selectPage(0); break;
        case '2': Display::selectPage(1); break;
        case '3': Display::selectPage(2); break;
        case '?':
            Serial.println("[diag] i=scan, d=status/registers, b=toggle button trace, 1/2/3=OLED page");
            break;
        default: break;
    }
}
}

void setup() {
    Serial.begin(115200);
    delay(200);
    Serial.printf("\n[boot] ESP32-C3 firmware %s\n", FIRMWARE_VERSION);
    LED::begin();
    otaBegin(FIRMWARE_VERSION);
    I2C::initI2C();
    Sensors::begin();
    PowerMonitor::begin();
    Display::begin();
    telemetryBegin();
}

void loop() {
    otaHandle();
    handleDiagnostics();
    Sensors::update();
    PowerMonitor::update();
    telemetryUpdate();
    Display::update();
    I2C::updateI2C();
    LED::update();
    delay(2);
}
