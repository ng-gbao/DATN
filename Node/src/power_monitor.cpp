#include "power_monitor.h"

namespace PowerMonitor {
namespace {
constexpr uint8_t CONFIG_REGISTER = 0x00;
constexpr uint8_t SHUNT_REGISTER = 0x01;
constexpr uint8_t BUS_REGISTER = 0x02;
// 16 V bus, +/-40 mV shunt, 64-sample averaging on both ADCs.
// ADC code 0b1110 takes 34.05 ms per channel (TI INA219, table 5).
constexpr uint16_t ADC_AVERAGE_64 = 0x0E;
constexpr uint16_t CONFIG = (ADC_AVERAGE_64 << 7) | (ADC_AVERAGE_64 << 3);
constexpr uint16_t TRIGGERED_MODE = 0x03;
constexpr uint16_t CONVERSION_READY = 0x02;
constexpr uint32_t READ_INTERVAL_MS = 1000;
constexpr uint32_t CONVERSION_WAIT_MS = 70;
constexpr uint32_t CONVERSION_TIMEOUT_MS = 250;
constexpr int32_t SHUNT_LIMIT_RAW = 4000;  // 40 mV / 10 uV.
constexpr float BUS_LIMIT_V = 16.0f;

Reading data;
bool firstRead = true, converting = false;
uint32_t lastRead = 0, conversionStarted = 0;
uint32_t readErrors = 0, conversionTimeouts = 0;

bool readRegister(uint8_t reg, uint16_t &value) {
    uint8_t bytes[2] = {};
    if (!I2C::readRegisters(ADDRESS, reg, bytes, sizeof(bytes))) return false;
    // INA219 registers are transmitted most significant byte first.
    value = (uint16_t(bytes[0]) << 8) | bytes[1];
    return true;
}

bool writeConfig(uint16_t config) {
    const uint8_t bytes[] = {CONFIG_REGISTER, uint8_t(config >> 8), uint8_t(config)};
    return I2C::writeBytes(ADDRESS, bytes, sizeof(bytes));
}

void fail(const char *reason, bool outOfRange = false) {
    data = Reading{};  // Never publish a failed read as zero or stale measurements.
    data.present = I2C::present(ADDRESS);
    data.outOfRange = outOfRange;
    converting = false;
    Serial.printf("[INA219] %s\n", reason);
}
}  // namespace

void begin() {
    data.present = I2C::present(ADDRESS);
    // Leave the ADC powered down until the first scheduled measurement.
    uint16_t config = 0;
    if (!data.present || !writeConfig(CONFIG) ||
        !readRegister(CONFIG_REGISTER, config) || config != CONFIG) {
        fail("Not initialized; will retry each second");
        return;
    }
    Serial.printf("[INA219] Ready at 0x%02X; shunt=%.4f ohm, range=+/-%.1f mA\n",
                  ADDRESS, SHUNT_OHMS, 40.0f / SHUNT_OHMS);
}

void update() {
    if (!I2C::ready()) return;
    const uint32_t now = millis();
    if (!converting) {
        if (!firstRead && uint32_t(now - lastRead) < READ_INTERVAL_MS) return;
        firstRead = false;
        lastRead = now;
        data.present = I2C::present(ADDRESS);
        if (!data.present || !writeConfig(CONFIG | TRIGGERED_MODE)) {
            ++readErrors;
            fail("Missing or I2C trigger failed");
            return;
        }
        conversionStarted = millis();
        converting = true;
        return;
    }

    const uint32_t elapsed = now - conversionStarted;
    if (elapsed < CONVERSION_WAIT_MS) return;
    uint16_t bus = 0;
    if (!readRegister(BUS_REGISTER, bus)) {
        ++readErrors;
        fail("I2C bus-voltage read failed");
        return;
    }
    if (!(bus & CONVERSION_READY)) {
        if (elapsed >= CONVERSION_TIMEOUT_MS) {
            ++conversionTimeouts;
            fail("Conversion timed out");
        }
        return;
    }

    uint16_t shunt = 0, config = 0;
    if (!readRegister(SHUNT_REGISTER, shunt) || !readRegister(CONFIG_REGISTER, config) ||
        (config & 0xFFF8) != CONFIG) {
        ++readErrors;
        fail("I2C read failed or configuration changed");
        return;
    }
    // Explicit two's complement conversion preserves negative current.
    const int32_t signedShunt = (shunt & 0x8000) ? int32_t(shunt) - 65536 : shunt;
    const float loadVoltage = (bus >> 3) * 0.004f;
    if (signedShunt <= -SHUNT_LIMIT_RAW || signedShunt >= SHUNT_LIMIT_RAW ||
        loadVoltage >= BUS_LIMIT_V) {
        fail("Outside configured 16 V / +/-40 mV range", true);
        return;
    }

    Reading sample;
    sample.present = sample.available = true;
    sample.loadVoltageV = loadVoltage;
    sample.shuntVoltageMv = signedShunt * 0.01f;
    sample.supplyVoltageV = loadVoltage + sample.shuntVoltageMv / 1000.0f;
    // Derive I = Vshunt / R and P = Vload * I directly. The hardware current
    // and power registers need a separate calibration value and are not used.
    sample.currentMa = sample.shuntVoltageMv / SHUNT_OHMS;
    sample.powerMw = sample.loadVoltageV * sample.currentMa;
    sample.updatedAt = millis();
    data = sample;
    converting = false;
    Serial.printf("[INA219] Load=%.3f V, Supply=%.3f V, Total=%.2f mA, Power=%.2f mW\n",
                  data.loadVoltageV, data.supplyVoltageV, data.currentMa, data.powerMw);
}

const Reading &get() { return data; }

void printDiagnostics() {
    Serial.printf("[diag] {\"kind\":\"power_monitor\",\"address\":%u,\"present\":%s,"
                  "\"available\":%s,\"out_of_range\":%s,\"converting\":%s,"
                  "\"shunt_ohms\":%.4f,\"read_errors\":%lu,\"timeouts\":%lu,\"updated_ms\":%lu",
                  ADDRESS, data.present ? "true" : "false", data.available ? "true" : "false",
                  data.outOfRange ? "true" : "false", converting ? "true" : "false", SHUNT_OHMS,
                  static_cast<unsigned long>(readErrors), static_cast<unsigned long>(conversionTimeouts),
                  static_cast<unsigned long>(data.updatedAt));
    auto value = [](const char *key, float number) {
        Serial.printf(",\"%s\":", key);
        if (isfinite(number)) Serial.print(number, 3);
        else Serial.print("null");
    };
    value("load_voltage_v", data.loadVoltageV);
    value("supply_voltage_v", data.supplyVoltageV);
    value("shunt_voltage_mv", data.shuntVoltageMv);
    value("current_ma", data.currentMa);
    value("power_mw", data.powerMw);
    Serial.println('}');
}

}  // namespace PowerMonitor
