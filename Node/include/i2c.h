#pragma once

#include <Arduino.h>
// User-assigned pins, reviewed against the C3 datasheet; wiring test pending.
// GPIO0/1 also support an optional 32 kHz crystal; none may be fitted when using I2C.
// Override these macros in build_flags, or edit the defaults after checking wiring.
#ifndef C3_I2C_SDA
#define C3_I2C_SDA 0
#endif
#ifndef C3_I2C_SCL
#define C3_I2C_SCL 1
#endif
#ifndef C3_BUTTON_PIN
#define C3_BUTTON_PIN 10
#endif
#ifndef C3_BUTTON_ACTIVE_HIGH
#define C3_BUTTON_ACTIVE_HIGH 1
#endif
// 0 = disabled, 1 = plain LED, 2 = one WS2812/NeoPixel.
// The configured ESP32-C3-DevKitM-1 has an onboard RGB LED on GPIO8.
#ifndef C3_LED_TYPE
#define C3_LED_TYPE 2
#endif
#ifndef C3_LED_PIN
#define C3_LED_PIN 8
#endif
#ifndef C3_LED_ACTIVE_HIGH
#define C3_LED_ACTIVE_HIGH 1
#endif
#ifndef C3_BME280_TEMP_OFFSET
#define C3_BME280_TEMP_OFFSET -2.0f
#endif
#ifndef C3_AHT2X_TEMP_OFFSET
#define C3_AHT2X_TEMP_OFFSET -4.0f
#endif
// INA219 breakout default: 0x40 with an R100 (0.1 ohm) shunt resistor.
#ifndef C3_INA219_ADDRESS
#define C3_INA219_ADDRESS 0x40
#endif
#ifndef C3_INA219_SHUNT_OHMS
#define C3_INA219_SHUNT_OHMS 0.1f
#endif

namespace Board {
constexpr bool safePeripheralPin(int pin) {
    // Reserve strapping GPIO2/8/9, embedded flash/power GPIO11..17,
    // USB GPIO18/19, and CH340 UART0 GPIO20/21.
    return pin >= 0 && pin <= 10 && pin != 2 && pin != 8 && pin != 9;
}
static_assert(safePeripheralPin(C3_I2C_SDA) && safePeripheralPin(C3_I2C_SCL),
              "I2C pins conflict with reserved C3 pins");
static_assert(C3_I2C_SDA != C3_I2C_SCL, "SDA and SCL must differ");
static_assert(C3_BUTTON_PIN == -1 || (safePeripheralPin(C3_BUTTON_PIN) &&
              C3_BUTTON_PIN != C3_I2C_SDA && C3_BUTTON_PIN != C3_I2C_SCL),
              "Button GPIO conflicts with reserved pins or I2C");
static_assert(C3_BUTTON_ACTIVE_HIGH == 0 || C3_BUTTON_ACTIVE_HIGH == 1,
              "Button polarity must be 0 or 1");
static_assert(C3_LED_TYPE >= 0 && C3_LED_TYPE <= 2, "Unknown LED type");
// Permit GPIO8 specifically for the DevKitM-1 onboard WS2812.
static_assert(C3_LED_TYPE == 0 || ((safePeripheralPin(C3_LED_PIN) ||
              (C3_LED_TYPE == 2 && C3_LED_PIN == 8)) &&
              C3_LED_PIN != C3_I2C_SDA && C3_LED_PIN != C3_I2C_SCL &&
              C3_LED_PIN != C3_BUTTON_PIN), "LED GPIO conflicts or was not configured");
}  // namespace Board

namespace I2C {
constexpr uint8_t SDA_PIN = C3_I2C_SDA;
constexpr uint8_t SCL_PIN = C3_I2C_SCL;
constexpr uint32_t CLOCK_HZ = 100000;
void initI2C();
bool ready();
bool present(uint8_t address);
bool readRegisters(uint8_t address, uint8_t reg, uint8_t *buffer, size_t length);
bool readBytes(uint8_t address, uint8_t *buffer, size_t length);
bool writeBytes(uint8_t address, const uint8_t *buffer, size_t length);
void scanI2C();
void updateI2C();
void printDiagnostics();
}  // namespace I2C

