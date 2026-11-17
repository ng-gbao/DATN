#pragma once

#include <Arduino.h>
#include <math.h>
#include "i2c.h"

namespace PowerMonitor {

constexpr uint8_t ADDRESS = C3_INA219_ADDRESS;
constexpr float SHUNT_OHMS = C3_INA219_SHUNT_OHMS;
static_assert(C3_INA219_ADDRESS >= 0x40 && C3_INA219_ADDRESS <= 0x4F,
              "INA219 address must be between 0x40 and 0x4F");
static_assert(SHUNT_OHMS > 0.0f, "INA219 shunt resistance must be positive");

// One shared rail: all measured loads must be powered through VIN+ -> VIN-.
struct Reading {
    bool present = false;
    bool available = false;
    bool outOfRange = false;
    float loadVoltageV = NAN;     // VIN- relative to GND.
    float supplyVoltageV = NAN;   // VIN+ = load voltage + shunt drop.
    float shuntVoltageMv = NAN;   // VIN+ minus VIN-; signed.
    float currentMa = NAN;        // Positive when current flows VIN+ -> VIN-.
    float powerMw = NAN;          // Load voltage * total load current.
    uint32_t updatedAt = 0;
};

void begin();
void update();
const Reading &get();
void printDiagnostics();

}  // namespace PowerMonitor
