#include "sensors.h"
#include "i2c.h"

#include <Wire.h>
#include <Adafruit_BME280.h>
#include <DFRobot_ENS160.h>

namespace Sensors {
namespace {
constexpr uint8_t BME_ADDR = 0x76;
constexpr uint8_t AHT_ADDR = 0x38;
constexpr uint8_t ENS_ADDR = 0x53;
constexpr uint32_t READ_INTERVAL_MS = 5000;
constexpr uint32_t CONVERSION_WAIT_MS = 90;
constexpr uint32_t CONVERSION_TIMEOUT_MS = 250;
Adafruit_BME280 bme;
DFRobot_ENS160_I2C ens(&Wire, ENS_ADDR);
Reading data, pending;
bool bmeReady = false, ahtReady = false, ensReady = false;
bool converting = false, firstRead = true;
bool bmePending = false, ahtPending = false;
uint32_t lastRead = 0, conversionStarted = 0;
uint32_t forcedTriggers = 0, forcedSamples = 0, ahtTriggers = 0, ahtSamples = 0;
uint32_t bmeReadFailures = 0, ahtReadFailures = 0, bmeTimeouts = 0, ahtTimeouts = 0;
uint8_t lastForcedControl = 0xFF;

bool validTemperature(float value) {
    return isfinite(value) && value >= -40.0f && value <= 85.0f;
}
bool validHumidity(float value) {
    return isfinite(value) && value >= 0.0f && value <= 100.0f;
}

void readBme(uint32_t elapsed) {
    if (!bmePending || elapsed < CONVERSION_WAIT_MS) return;
    uint8_t status = 0;
    if (!I2C::readRegisters(BME_ADDR, 0xF3, &status, 1)) {
        ++bmeReadFailures;
        bmePending = false;
        return;
    }
    if (status & 0x08) {
        if (elapsed >= CONVERSION_TIMEOUT_MS) { bmePending = false; ++bmeTimeouts; }
        return;
    }
    const float t = bme.readTemperature();
    const float h = bme.readHumidity();
    const float p = bme.readPressure() / 100.0f;
    if (I2C::present(BME_ADDR) && validTemperature(t) && validHumidity(h) &&
        isfinite(p) && p > 300.0f && p < 1200.0f) {
        pending.temperature = t;
        pending.temperatureCal = t + BME280_TEMP_OFFSET;
        pending.humidity = h;
        pending.pressure = p;
        pending.bmeOK = true;
        ++forcedSamples;
    }
    bmePending = false;
}

void readAht(uint32_t elapsed) {
    if (!ahtPending || elapsed < CONVERSION_WAIT_MS) return;
    // Same 20-bit conversion as Adafruit_AHTX0, with a bounded busy wait.
    uint8_t frame[6] = {};
    if (!I2C::readBytes(AHT_ADDR, frame, sizeof(frame))) {
        ++ahtReadFailures;
        ahtPending = false;
        return;
    }
    if (frame[0] & 0x80) {
        if (elapsed >= CONVERSION_TIMEOUT_MS) { ahtPending = false; ++ahtTimeouts; }
        return;
    }
    ahtPending = false;
    if (!(frame[0] & 0x08)) return;  // Calibration not ready.
    const uint32_t rawH = (uint32_t(frame[1]) << 12) | (uint32_t(frame[2]) << 4) | (frame[3] >> 4);
    const uint32_t rawT = (uint32_t(frame[3] & 0x0F) << 16) | (uint32_t(frame[4]) << 8) | frame[5];
    const float t = rawT * (200.0f / 1048576.0f) - 50.0f;
    const float h = rawH * (100.0f / 1048576.0f);
    if (validTemperature(t) && validHumidity(h)) {
        pending.ahtTemperature = t;
        pending.ahtTemperatureCal = t + AHT2X_TEMP_OFFSET;
        pending.ahtHumidity = h;
        pending.ahtOK = true;
        ++ahtSamples;
    }
}

void finishReading() {
    if (ensReady && pending.ensPresent) {
        // Preserve S3 compensation: RAW AHT2x first, RAW BME280 fallback.
        if (pending.ahtOK) {
            ens.setTempAndHum(pending.ahtTemperature, pending.ahtHumidity);
            pending.ensCompensationSource = "aht2x_raw";
        } else if (pending.bmeOK) {
            ens.setTempAndHum(pending.temperature, pending.humidity);
            pending.ensCompensationSource = "bme280_raw";
        }
        // Check every returned byte instead of using getters that ignore I2C errors.
        uint8_t frame[6] = {};
        if (I2C::readRegisters(ENS_ADDR, 0x20, frame, sizeof(frame))) {
            pending.ensStatus = (frame[0] >> 2) & 0x03;
            const uint8_t aqi = frame[1];
            if (pending.ensStatus == 0 && aqi >= 1 && aqi <= 5) {
                pending.aqi = aqi;
                pending.tvoc = uint16_t(frame[2]) | (uint16_t(frame[3]) << 8);
                pending.eco2 = uint16_t(frame[4]) | (uint16_t(frame[5]) << 8);
                pending.ensOK = true;
            }
        }
    }
    pending.updatedAt = millis();
    data = pending;
    converting = false;
    if (data.bmeOK) {
        Serial.printf("[BME280] T(raw)=%.2f C, T(cal)=%.2f C, H=%.2f %%, P=%.2f hPa\n",
                      data.temperature, data.temperatureCal, data.humidity, data.pressure);
    } else Serial.println("[BME280] No valid data");
    if (data.ahtOK) {
        Serial.printf("[AHT2x] T(raw)=%.2f C, T(cal)=%.2f C, H=%.2f %%\n",
                      data.ahtTemperature, data.ahtTemperatureCal, data.ahtHumidity);
    } else Serial.println("[AHT2x] No valid data");
    if (data.ensOK) {
        Serial.printf("[ENS160] AQI=%u, TVOC=%u ppb, eCO2=%u ppm\n", data.aqi, data.tvoc, data.eco2);
    } else Serial.printf("[ENS160] No valid data, status=%u\n", data.ensStatus);
}
}  // namespace

void begin() {
    if (!I2C::ready()) {
        Serial.println("[sensors] I2C unavailable; continuing without sensors");
        return;
    }
    uint8_t id = 0;
    if (I2C::readRegisters(BME_ADDR, 0xD0, &id, 1) && id == 0x60) {
        bmeReady = bme.begin(BME_ADDR, &Wire);
        if (bmeReady) {
            bme.setSampling(Adafruit_BME280::MODE_FORCED, Adafruit_BME280::SAMPLING_X1,
                            Adafruit_BME280::SAMPLING_X1, Adafruit_BME280::SAMPLING_X1,
                            Adafruit_BME280::FILTER_OFF);
        }
    } else if (id == 0x58) {
        Serial.println("[BME280] BMP280 found; BME280 humidity support unavailable");
    }
    if (I2C::present(AHT_ADDR)) {
        const uint8_t reset[] = {0xBA};
        if (I2C::writeBytes(AHT_ADDR, reset, sizeof(reset))) {
            delay(40);  // Startup only; no polling loop.
            const uint8_t calibrate[] = {0xBE, 0x08, 0x00};
            ahtReady = I2C::writeBytes(AHT_ADDR, calibrate, sizeof(calibrate));
            delay(10);
        }
    }
    if (I2C::present(ENS_ADDR)) ensReady = ens.begin() == NO_ERR;
    Serial.printf("[sensors] BME280=%s, AHT2x=%s, ENS160=%s; offsets %.2f/%.2f C\n",
                  bmeReady ? "initialized" : "missing", ahtReady ? "initialized" : "missing",
                  ensReady ? "initialized" : "missing", BME280_TEMP_OFFSET, AHT2X_TEMP_OFFSET);
}

void update() {
    const uint32_t now = millis();
    if (!converting) {
        if (!firstRead && now - lastRead < READ_INTERVAL_MS) return;
        firstRead = false;
        lastRead = now;
        pending = Reading{};
        pending.bmePresent = I2C::present(BME_ADDR);
        pending.ahtPresent = I2C::present(AHT_ADDR);
        pending.ensPresent = I2C::present(ENS_ADDR);
        // x1 temperature, x1 pressure, forced mode; humidity remains x1.
        const uint8_t forced[] = {0xF4, 0x25};
        const uint8_t trigger[] = {0xAC, 0x33, 0x00};
        bmePending = bmeReady && pending.bmePresent && I2C::writeBytes(BME_ADDR, forced, sizeof(forced));
        ahtPending = ahtReady && pending.ahtPresent && I2C::writeBytes(AHT_ADDR, trigger, sizeof(trigger));
        if (bmePending) {
            ++forcedTriggers;
            lastForcedControl = 0xFF;
            I2C::readRegisters(BME_ADDR, 0xF4, &lastForcedControl, 1);
        }
        if (ahtPending) ++ahtTriggers;
        conversionStarted = millis();
        converting = true;
    }
    const uint32_t elapsed = millis() - conversionStarted;
    readBme(elapsed);
    readAht(elapsed);
    if (!bmePending && !ahtPending) finishReading();
}

const Reading &get() { return data; }

void printDiagnostics() {
    auto reg = [](const char *name, uint8_t address, uint8_t number, uint8_t size = 1) {
        uint8_t bytes[2] = {};
        Serial.printf(",\"%s\":", name);
        if (I2C::readRegisters(address, number, bytes, size)) {
            Serial.print(unsigned(bytes[0]) | (size == 2 ? unsigned(bytes[1]) << 8 : 0));
        } else Serial.print("null");
    };
    Serial.printf("[diag] {\"kind\":\"sensors\",\"bme_initialized\":%s,\"aht_initialized\":%s,"
                  "\"ens_initialized\":%s,\"converting\":%s",
                  bmeReady ? "true" : "false", ahtReady ? "true" : "false",
                  ensReady ? "true" : "false", converting ? "true" : "false");
    reg("bme_chip_id", BME_ADDR, 0xD0);
    reg("bme_control", BME_ADDR, 0xF4);
    reg("bme_humidity_control", BME_ADDR, 0xF2);
    reg("bme_status", BME_ADDR, 0xF3);
    uint8_t ahtStatus = 0;
    Serial.print(",\"aht_status\":");
    if (I2C::readBytes(AHT_ADDR, &ahtStatus, 1)) Serial.print(ahtStatus);
    else Serial.print("null");
    reg("ens_part_id", ENS_ADDR, 0x00, 2);
    reg("ens_mode", ENS_ADDR, 0x10);
    reg("ens_status_register", ENS_ADDR, 0x20);
    reg("ens_compensation_temperature_word", ENS_ADDR, 0x13, 2);
    reg("ens_compensation_humidity_word", ENS_ADDR, 0x15, 2);
    Serial.printf(",\"bme_forced_triggers\":%lu,\"bme_forced_samples\":%lu,\"last_forced_control\":%u,"
                  "\"aht_triggers\":%lu,\"aht_samples\":%lu,\"bme_read_failures\":%lu,"
                  "\"aht_read_failures\":%lu,\"bme_busy_timeouts\":%lu,\"aht_busy_timeouts\":%lu}\n",
                  static_cast<unsigned long>(forcedTriggers), static_cast<unsigned long>(forcedSamples), lastForcedControl,
                  static_cast<unsigned long>(ahtTriggers), static_cast<unsigned long>(ahtSamples),
                  static_cast<unsigned long>(bmeReadFailures), static_cast<unsigned long>(ahtReadFailures),
                  static_cast<unsigned long>(bmeTimeouts), static_cast<unsigned long>(ahtTimeouts));
}
}  // namespace Sensors
