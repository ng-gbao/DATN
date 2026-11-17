#include "i2c.h"
#include <Wire.h>

namespace I2C {
namespace {
bool initialized = false;
uint8_t scanAddress = 0;
uint8_t deviceCount = 0;
uint8_t found[112] = {};
uint32_t scanSequence = 0, scanStartedMs = 0;
uint16_t scanNacks = 0, scanErrors = 0, scanTimeouts = 0;
const char *identify(uint8_t address) {
    switch (address) {
        case 0x76: case 0x77: return "BME280/BMP280 (possible)";
        case 0x38: return "AHT2x (possible)";
        case 0x52: case 0x53: return "ENS160 (possible)";
        case 0x3C: case 0x3D: return "OLED (possible)";
        case C3_INA219_ADDRESS: return "INA219 (possible)";
        default: return "unknown";
    }
}
}

void initI2C() {
    initialized = Wire.begin(SDA_PIN, SCL_PIN, CLOCK_HZ);
    Wire.setTimeOut(20);
    Serial.printf("[I2C] %s: SDA=GPIO%u, SCL=GPIO%u, %lu Hz, timeout=20 ms\n",
                  initialized ? "ready" : "failed", SDA_PIN, SCL_PIN,
                  static_cast<unsigned long>(CLOCK_HZ));
    if (initialized) scanI2C();
}

bool ready() { return initialized; }

bool present(uint8_t address) {
    if (!initialized) return false;
    Wire.beginTransmission(address);
    return Wire.endTransmission() == 0;
}

bool readBytes(uint8_t address, uint8_t *buffer, size_t length) {
    if (!initialized || Wire.requestFrom(address, static_cast<uint8_t>(length)) != length) {
        while (Wire.available()) Wire.read();
        return false;
    }
    for (size_t i = 0; i < length; ++i) buffer[i] = Wire.read();
    return true;
}

bool readRegisters(uint8_t address, uint8_t reg, uint8_t *buffer, size_t length) {
    if (!initialized) return false;
    Wire.beginTransmission(address);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) return false;
    return readBytes(address, buffer, length);
}

bool writeBytes(uint8_t address, const uint8_t *buffer, size_t length) {
    if (!initialized) return false;
    Wire.beginTransmission(address);
    const bool written = Wire.write(buffer, length) == length;
    return Wire.endTransmission() == 0 && written;
}

void scanI2C() {
    if (!initialized) return;
    if (scanAddress != 0) {
        Serial.println("[I2C] Scan already in progress");
        return;
    }
    deviceCount = 0;
    scanNacks = scanErrors = scanTimeouts = 0;
    ++scanSequence;
    scanStartedMs = millis();
    scanAddress = 0x08;
    Serial.printf("[I2C] Starting cooperative scan %lu\n", static_cast<unsigned long>(scanSequence));
}

void updateI2C() {
    if (!initialized || scanAddress == 0) return;
    const uint8_t address = scanAddress++;
    Wire.beginTransmission(address);
    const uint8_t error = Wire.endTransmission();
    if (error == 0) {
        found[deviceCount] = address;
        ++deviceCount;
        Serial.printf("[I2C] 0x%02X: %s\n", address, identify(address));
    } else if (error == 2) {
        ++scanNacks;  // Normal address NACK on unoccupied addresses.
    } else {
        ++scanErrors;
        if (error == 5) ++scanTimeouts;
        Serial.printf("[I2C] Scan error: address=0x%02X code=%u\n", address, error);
    }
    if (scanAddress > 0x77) {
        Serial.printf("[I2C] Scan complete: %u device(s)\n", deviceCount);
        Serial.printf("[diag] {\"kind\":\"i2c_scan\",\"sequence\":%lu,\"started_ms\":%lu,"
                      "\"finished_ms\":%lu,\"sda\":%u,\"scl\":%u,\"hz\":%lu,\"addresses\":[",
                      static_cast<unsigned long>(scanSequence), static_cast<unsigned long>(scanStartedMs),
                      static_cast<unsigned long>(millis()), SDA_PIN, SCL_PIN, static_cast<unsigned long>(CLOCK_HZ));
        for (uint8_t i = 0; i < deviceCount; ++i) {
            if (i) Serial.print(',');
            Serial.print(found[i]);
        }
        Serial.printf("],\"nacks\":%u,\"errors\":%u,\"timeouts\":%u,\"sda_level\":%d,\"scl_level\":%d}\n",
                      scanNacks, scanErrors, scanTimeouts, digitalRead(SDA_PIN), digitalRead(SCL_PIN));
        scanAddress = 0;
    }
}

void printDiagnostics() {
    Serial.printf("[diag] {\"kind\":\"i2c\",\"initialized\":%s,\"sda\":%u,\"scl\":%u,"
                  "\"hz\":%lu,\"timeout_ms\":%u,\"sda_level\":%d,\"scl_level\":%d,\"scanning\":%s}\n",
                  initialized ? "true" : "false", SDA_PIN, SCL_PIN,
                  static_cast<unsigned long>(Wire.getClock()), Wire.getTimeOut(),
                  digitalRead(SDA_PIN), digitalRead(SCL_PIN), scanAddress ? "true" : "false");
}
}  // namespace I2C
