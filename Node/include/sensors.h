#pragma once

#include <Arduino.h>
#include <math.h>
#include "i2c.h"

namespace Sensors {

// S3 calibration is hardware-specific. Calibrate this C3 assembly separately.
constexpr float BME280_TEMP_OFFSET = C3_BME280_TEMP_OFFSET;
constexpr float AHT2X_TEMP_OFFSET = C3_AHT2X_TEMP_OFFSET;

struct Reading {
    bool bmePresent = false;
    bool ahtPresent = false;
    bool ensPresent = false;
    const char *ensCompensationSource = "none";
    // BME280
    float temperature = NAN;       // Raw temperature (C)
    float temperatureCal = NAN;    // Calibrated temperature (C)
    float humidity = NAN;          // Relative humidity (%)
    float pressure = NAN;          // Pressure (hPa)
    bool bmeOK = false;

    // AHT2x
    float ahtTemperature = NAN;     // Raw temperature (C)
    float ahtTemperatureCal = NAN;  // Calibrated temperature (C)
    float ahtHumidity = NAN;        // Relative humidity (%)
    bool ahtOK = false;

    // ENS160
    uint8_t ensStatus = 0xFF;
    uint8_t aqi = 0;
    uint16_t tvoc = 0;
    uint16_t eco2 = 0;
    bool ensOK = false;

    uint32_t updatedAt = 0;
};

void begin();
void update();
const Reading& get();
void printDiagnostics();

} // namespace Sensors
