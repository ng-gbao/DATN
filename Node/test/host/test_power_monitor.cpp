#include "power_monitor.h"

#include <cassert>
#include <cmath>
#include <iostream>
#include <limits>
#include <string>

HostSerial Serial;
namespace {
uint32_t now = 0;
bool connected = true, writeOK = true, conversionReady = true;
int failedRegister = -1;
uint16_t config = 0, busCounts = 825;  // 3.300 V / 4 mV.
int16_t shuntCounts = 500;             // 5.000 mV / 10 uV.
unsigned writes = 0;

void closeTo(float actual, float expected) {
    assert(std::fabs(actual - expected) < 0.002f);
}

void completeConversion() {
    now += 70;
    PowerMonitor::update();
}

void nextSample() {
    now += 1000;
    PowerMonitor::update();
    completeConversion();
}

void assertUnavailable() {
    const auto &d = PowerMonitor::get();
    assert(!d.available);
    assert(std::isnan(d.loadVoltageV) && std::isnan(d.currentMa) && std::isnan(d.powerMw));
    Serial.output.clear();
    PowerMonitor::printDiagnostics();
    assert(Serial.output.find("\"current_ma\":null") != std::string::npos);
    assert(Serial.output.find("\"available\":false") != std::string::npos);
}
}  // namespace

uint32_t millis() { return now; }

namespace I2C {
bool ready() { return true; }
bool present(uint8_t address) {
    assert(address == PowerMonitor::ADDRESS);
    return connected;
}
bool writeBytes(uint8_t address, const uint8_t *buffer, size_t length) {
    assert(address == PowerMonitor::ADDRESS && length == 3 && buffer[0] == 0);
    ++writes;
    if (!connected || !writeOK) return false;
    config = (uint16_t(buffer[1]) << 8) | buffer[2];
    return true;
}
bool readRegisters(uint8_t address, uint8_t reg, uint8_t *buffer, size_t length) {
    assert(address == PowerMonitor::ADDRESS && length == 2);
    if (!connected || reg == failedRegister) return false;
    uint16_t value = 0;
    switch (reg) {
        case 0: value = config; break;
        case 1: value = static_cast<uint16_t>(shuntCounts); break;
        case 2: value = (busCounts << 3) | (conversionReady ? 2 : 0); break;
        default: assert(false);  // Must not use uncalibrated current/power registers.
    }
    buffer[0] = value >> 8;
    buffer[1] = value & 0xFF;
    return true;
}
}  // namespace I2C

int main(int argc, char **argv) {
    assert(argc == 2);
    const std::string scenario = argv[1];
    if (scenario == "missing") connected = false;
    if (scenario == "rollover") now = std::numeric_limits<uint32_t>::max() - 30;
    PowerMonitor::begin();
    if (connected) assert(config == 0x0770);  // 16 V, gain 1, 64 averages, powered down.
    PowerMonitor::update();

    if (scenario == "missing") {
        assertUnavailable();
        assert(!PowerMonitor::get().present);
        connected = true;
        nextSample();
    } else if (scenario == "timeout") {
        conversionReady = false;
        completeConversion();
        assertUnavailable();
        now += 180;
        PowerMonitor::update();
        assertUnavailable();
        assert(Serial.output.find("\"timeouts\":1") != std::string::npos);
        conversionReady = true;
        nextSample();
    } else {
        assert(config == 0x0773);  // Trigger shunt and bus together.
        now += 69;
        PowerMonitor::update();
        assert(!PowerMonitor::get().available);  // No blocking or premature publication.
        ++now;
        PowerMonitor::update();
    }

    const auto initial = PowerMonitor::get();
    assert(initial.available && initial.present && !initial.outOfRange);
    closeTo(initial.loadVoltageV, 3.300f);
    closeTo(initial.supplyVoltageV, 3.305f);
    closeTo(initial.shuntVoltageMv, 5.0f);
    closeTo(initial.currentMa, 5.0f / PowerMonitor::SHUNT_OHMS);
    closeTo(initial.powerMw, 16.5f / PowerMonitor::SHUNT_OHMS);
    const unsigned previousWrites = writes;
    now += 100;
    PowerMonitor::update();
    assert(writes == previousWrites);  // One sample starts per second.

    if (scenario == "negative" || scenario == "zero") {
        shuntCounts = scenario == "negative" ? -500 : 0;
        nextSample();
        assert(PowerMonitor::get().available);
        const float expected = scenario == "negative" ? -5.0f / PowerMonitor::SHUNT_OHMS : 0.0f;
        closeTo(PowerMonitor::get().currentMa, expected);
        closeTo(PowerMonitor::get().powerMw, expected * 3.3f);
    } else if (scenario == "bus_failure" || scenario == "shunt_failure" || scenario == "config_failure" ||
               scenario == "disconnect" || scenario == "write_failure") {
        if (scenario == "disconnect") connected = false;
        else if (scenario == "write_failure") writeOK = false;
        else failedRegister = scenario == "bus_failure" ? 2 : scenario == "shunt_failure" ? 1 : 0;
        nextSample();
        assertUnavailable();
        assert(PowerMonitor::get().present == connected);
        connected = writeOK = true;
        failedRegister = -1;
        nextSample();
        assert(PowerMonitor::get().available);
    } else if (scenario == "shunt_limit" || scenario == "negative_limit" || scenario == "bus_limit") {
        if (scenario == "bus_limit") busCounts = 4000;
        else shuntCounts = scenario == "negative_limit" ? -4000 : 4000;
        nextSample();
        assertUnavailable();
        assert(PowerMonitor::get().outOfRange);
        shuntCounts = 500;
        busCounts = 825;
        nextSample();
        assert(PowerMonitor::get().available && !PowerMonitor::get().outOfRange);
    } else if (scenario == "reset") {
        now += 1000;
        PowerMonitor::update();
        config = 0x399F;  // Device reset between trigger and read.
        completeConversion();
        assertUnavailable();
        nextSample();
        assert(PowerMonitor::get().available);
    }
    std::cout << "PASS " << scenario << " (shunt " << PowerMonitor::SHUNT_OHMS << " ohm)\n";
}
